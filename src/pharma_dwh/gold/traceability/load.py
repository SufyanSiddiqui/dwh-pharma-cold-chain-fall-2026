"""Build the Phase 3 TCI star schema (Gold) from Silver.

Runs after the Phase 2 Gold load (it reuses dim_warehouse, dim_plant, fact_manufacturer_delivery
and fact_sales). Each public function is one Airflow task.
"""

from __future__ import annotations

import logging

import duckdb

from pharma_dwh.gold.inventory.load import connect as connect_ier
from pharma_dwh.gold.sdi.load import SQL_DIR, _count, _run_sql_file, export_parquet_for_powerbi

LOGGER = logging.getLogger(__name__)
FACTS = ("fact_iot_reading", "fact_thermal_exposure_hourly", "fact_lot_trace")


def connect(attach_silver: bool = True) -> duckdb.DuckDBPyConnection:
    connection = connect_ier(attach_silver)  # also creates the Phase 1 and 2 tables
    connection.execute((SQL_DIR / "gold" / "traceability" / "ddl" / "01_create_gold_tci.sql").read_text())
    return connection


def build_dimensions() -> dict[str, int]:
    connection = connect()
    try:
        _run_sql_file(connection, "gold/traceability/load/01_load_dimensions.sql")
        tables = ["dim_time_of_day", "dim_storage_zone", "dim_device", "dim_carrier",
                  "junk_reading_status", "junk_trace_status"]
        counts = {table: _count(connection, f"gold.{table}") for table in tables}
        LOGGER.info("Gold Phase 3 dimensions: %s", counts)
        return counts
    finally:
        connection.close()


def load_facts() -> dict[str, int]:
    connection = connect()
    try:
        before = {t: _count(connection, f"gold.{t}") for t in FACTS}
        _run_sql_file(connection, "gold/traceability/load/02_load_facts.sql")
        result = {}
        for table, old in before.items():
            new = _count(connection, f"gold.{table}")
            result[f"{table}_rows"] = new
            result[f"{table}_inserted"] = new - old
        LOGGER.info("Gold Phase 3 facts: %s", result)
        return result
    finally:
        connection.close()


# Each check returns the number of bad rows; anything above 0 fails the task.
CHECKS = {
    "fact_iot_reading rows missing vs Silver":
        "SELECT (SELECT COUNT(*) FROM silver_db.silver.iot_reading) - (SELECT COUNT(*) FROM gold.fact_iot_reading)",
    "fact_iot_reading rows with an unknown date, device or status":
        "SELECT COUNT(*) FROM gold.fact_iot_reading WHERE -1 IN (ReadingDateKey, DeviceKey, ReadingStatusKey)",
    "zone readings without a zone or warehouse":
        """SELECT COUNT(*) FROM gold.fact_iot_reading AS f JOIN gold.dim_device AS d USING (DeviceKey)
           WHERE d.AssetType = 'Warehouse zone' AND -1 IN (f.StorageZoneKey, f.WarehouseKey)""",
    "shipment readings without a carrier":
        """SELECT COUNT(*) FROM gold.fact_iot_reading AS f JOIN gold.dim_device AS d USING (DeviceKey)
           WHERE d.AssetType = 'Shipment' AND f.CarrierKey = -1""",
    "hourly readings differ from fact_iot_reading":
        "SELECT ABS((SELECT COUNT(*) FROM gold.fact_iot_reading) - (SELECT COALESCE(SUM(ReadingCount), 0) FROM gold.fact_thermal_exposure_hourly))",
    "fact_lot_trace lots missing vs Silver":
        "SELECT (SELECT COUNT(DISTINCT WarehouseLotID) FROM silver_db.silver.warehouse_inventory) - (SELECT COUNT(*) FROM gold.fact_lot_trace)",
    "fact_lot_trace rows with an unknown key":
        """SELECT COUNT(*) FROM gold.fact_lot_trace
           WHERE -1 IN (LotReceiptDateKey, MedicineKey, WarehouseKey, StorageZoneKey, TraceStatusKey)""",
    "fact_lot_trace lots that sold more than they received":
        "SELECT COUNT(*) FROM gold.fact_lot_trace WHERE SoldPacks > ReceivedPacks",
}


def validate() -> dict[str, int]:
    connection = connect()
    try:
        results = {name: connection.execute(sql).fetchone()[0] for name, sql in CHECKS.items()}
    finally:
        connection.close()
    for name, bad_rows in results.items():
        LOGGER.info("Check %-60s bad rows: %s", name, bad_rows)
    failed = {name: n for name, n in results.items() if n != 0}
    if failed:
        raise ValueError(f"Gold Phase 3 validation failed: {failed}")
    return results


POWERBI_VIEWS = ("tci_exposure", "tci_deliveries", "tci_lots", "tci_date", "tci_warehouse", "tci_zone", "tci_carrier")
# 11 relationships: each fact key must find its dimension row.
_KEY_LOOKUPS = [("tci_exposure", "DateKey", "tci_date", "DateKey"),
                ("tci_exposure", "WarehouseKey", "tci_warehouse", "WarehouseKey"),
                ("tci_exposure", "StorageZoneKey", "tci_zone", "StorageZoneKey"),
                ("tci_exposure", "CarrierKey", "tci_carrier", "CarrierKey"),
                ("tci_deliveries", "DateKey", "tci_date", "DateKey"),
                ("tci_deliveries", "WarehouseKey", "tci_warehouse", "WarehouseKey"),
                ("tci_deliveries", "CarrierKey", "tci_carrier", "CarrierKey"),
                ("tci_lots", "DateKey", "tci_date", "DateKey"),
                ("tci_lots", "WarehouseKey", "tci_warehouse", "WarehouseKey"),
                ("tci_lots", "StorageZoneKey", "tci_zone", "StorageZoneKey"),
                ("tci_lots", "CarrierKey", "tci_carrier", "CarrierKey")]
POWERBI_CHECKS = {
    f"{fact}.{key} without a row in {dim}":
        f"SELECT COUNT(*) FROM gold.powerbi.{fact} WHERE {key} NOT IN (SELECT {dim_key} FROM gold.powerbi.{dim})"
    for fact, key, dim, dim_key in _KEY_LOOKUPS
}
POWERBI_CHECKS |= {
    "dimension keys that are not unique":
        """SELECT (SELECT COUNT(*) - COUNT(DISTINCT DateKey) FROM gold.powerbi.tci_date)
                + (SELECT COUNT(*) - COUNT(DISTINCT WarehouseKey) FROM gold.powerbi.tci_warehouse)
                + (SELECT COUNT(*) - COUNT(DISTINCT StorageZoneKey) FROM gold.powerbi.tci_zone)
                + (SELECT COUNT(*) - COUNT(DISTINCT CarrierKey) FROM gold.powerbi.tci_carrier)""",
    "Power BI column types other than text, whole number, double, date or timestamp":
        """SELECT COUNT(*) FROM duckdb_columns()
           WHERE database_name = 'gold' AND schema_name = 'powerbi' AND starts_with(table_name, 'tci_')
             AND data_type NOT IN ('VARCHAR', 'BIGINT', 'INTEGER', 'DOUBLE', 'DATE', 'TIMESTAMP')""",
    "zone breach readings from the views differ from agg_excursion_month":
        """SELECT ABS((SELECT COALESCE(SUM(BreachReadingCount), 0) FROM gold.powerbi.tci_exposure WHERE AssetType = 'Warehouse zone')
                    - (SELECT COALESCE(SUM(BreachReadings), 0) FROM gold.agg_excursion_month))""",
}


def refresh_summary_tables() -> dict[str, int]:
    """Rebuild the summary tables and the Power BI views, then check the views."""
    connection = connect(attach_silver=False)
    try:
        _run_sql_file(connection, "gold/optimization/03_tci_summary_tables.sql")
        _run_sql_file(connection, "gold/powerbi/03_tci_powerbi_views.sql")
        tables = ("agg_excursion_month", "agg_carrier_quarter", "agg_lot_trace_warehouse")
        counts = {t: _count(connection, f"gold.{t}") for t in tables}
        counts |= {v: _count(connection, f"gold.powerbi.{v}") for v in POWERBI_VIEWS}
        failed = {name: n for name, sql in POWERBI_CHECKS.items() if (n := connection.execute(sql).fetchone()[0])}
    finally:
        connection.close()
    LOGGER.info("Phase 3 summary tables and Power BI views: %s", counts)
    if failed:
        raise ValueError(f"Power BI view checks failed: {failed}")
    return counts


def export_for_powerbi() -> dict:
    """Phase 3 (TCI) report files: warehouse/parquet/tci (see sdi.load.export_parquet_for_powerbi)."""
    return export_parquet_for_powerbi("tci", POWERBI_VIEWS)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    build_dimensions()
    load_facts()
    validate()
    refresh_summary_tables()
    export_for_powerbi()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
