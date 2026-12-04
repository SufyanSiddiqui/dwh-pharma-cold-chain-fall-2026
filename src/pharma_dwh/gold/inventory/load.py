"""Build the Phase 2 IER star schema (Gold) from Silver.

Runs after the Phase 1 Gold load (it reuses dim_date, dim_location and the
dim_medicine versions). Each public function is one Airflow task.
"""

from __future__ import annotations

import logging

import duckdb

from pharma_dwh.gold.sdi.load import (SQL_DIR, _count, _run_sql_file, connect_gold,
                                       export_parquet_for_powerbi)

LOGGER = logging.getLogger(__name__)
FACTS = ("fact_warehouse_inventory", "fact_manufacturing_batch", "fact_manufacturer_delivery")


def connect(attach_silver: bool = True) -> duckdb.DuckDBPyConnection:
    connection = connect_gold(attach_silver)  # also creates the Phase 1 tables
    connection.execute((SQL_DIR / "gold" / "inventory" / "ddl" / "01_create_gold_ier.sql").read_text())
    return connection


def build_dimensions() -> dict[str, int]:
    connection = connect()
    try:
        _run_sql_file(connection, "gold/inventory/load/01_load_dimensions.sql")
        tables = ["dim_warehouse", "dim_plant", "junk_inventory_status", "junk_batch_quality", "junk_shipment_profile"]
        counts = {table: _count(connection, f"gold.{table}") for table in tables}
        LOGGER.info("Gold Phase 2 dimensions: %s", counts)
        return counts
    finally:
        connection.close()


def load_facts() -> dict[str, int]:
    connection = connect()
    try:
        before = {t: _count(connection, f"gold.{t}") for t in FACTS}
        _run_sql_file(connection, "gold/inventory/load/02_load_facts.sql")
        result = {}
        for table, old in before.items():
            new = _count(connection, f"gold.{table}")
            result[f"{table}_rows"] = new
            result[f"{table}_inserted"] = new - old
        LOGGER.info("Gold Phase 2 facts: %s", result)
        return result
    finally:
        connection.close()


# Each check returns the number of bad rows; anything above 0 fails the task.
CHECKS = {
    "fact_warehouse_inventory rows missing vs Silver":
        "SELECT (SELECT COUNT(*) FROM silver_db.silver.warehouse_inventory) - (SELECT COUNT(*) FROM gold.fact_warehouse_inventory)",
    "fact_manufacturing_batch rows missing vs Silver":
        "SELECT (SELECT COUNT(*) FROM silver_db.silver.manufacturing_batch) - (SELECT COUNT(*) FROM gold.fact_manufacturing_batch)",
    "fact_manufacturer_delivery rows missing vs Silver":
        "SELECT (SELECT COUNT(*) FROM silver_db.silver.shipment_line) - (SELECT COUNT(*) FROM gold.fact_manufacturer_delivery)",
    "fact_warehouse_inventory rows with an unknown key":
        """SELECT COUNT(*) FROM gold.fact_warehouse_inventory
           WHERE -1 IN (SnapshotDateKey, LotReceiptDateKey, ExpiryDateKey, WarehouseKey, MedicineKey, InventoryStatusKey)""",
    "fact_warehouse_inventory rows without stock thresholds":
        "SELECT COUNT(*) FROM gold.fact_warehouse_inventory WHERE SafetyStockPacks IS NULL",
    "fact_manufacturing_batch rows with an unknown key":
        """SELECT COUNT(*) FROM gold.fact_manufacturing_batch
           WHERE -1 IN (ActualCompletionDateKey, ExpiryDateKey, MedicineKey, PlantKey, BatchQualityKey)""",
    "fact_manufacturing_batch duplicate ProductionBatchID":
        "SELECT COUNT(*) - COUNT(DISTINCT ProductionBatchID) FROM gold.fact_manufacturing_batch",
    "fact_manufacturer_delivery rows with an unknown key":
        """SELECT COUNT(*) FROM gold.fact_manufacturer_delivery
           WHERE -1 IN (DispatchDateKey, ActualDeliveryDateKey, MedicineKey, OriginPlantKey,
                        DestinationWarehouseKey, ShipmentProfileKey)""",
    "fact_manufacturer_delivery lines where received + damaged + short <> shipped":
        """SELECT COUNT(*) FROM gold.fact_manufacturer_delivery
           WHERE ReceivedQuantityPacks + DamagedQuantityPacks + ShortQuantityPacks <> ShippedQuantityPacks""",
    "dim_warehouse rows without a location":
        "SELECT COUNT(*) FROM gold.dim_warehouse WHERE WarehouseKey > 0 AND LocationKey = -1",
}


def validate() -> dict[str, int]:
    connection = connect()
    try:
        results = {name: connection.execute(sql).fetchone()[0] for name, sql in CHECKS.items()}
    finally:
        connection.close()
    for name, bad_rows in results.items():
        LOGGER.info("Check %-75s bad rows: %s", name, bad_rows)
    failed = {name: n for name, n in results.items() if n != 0}
    if failed:
        raise ValueError(f"Gold Phase 2 validation failed: {failed}")
    return results


POWERBI_VIEWS = ("ier_inventory", "ier_deliveries", "ier_date", "ier_warehouse", "ier_medicine",
                 "ier_stock_status", "ier_shipment_profile")
# Each fact key must find its dimension row, or Power BI shows a blank member and the slicers miss rows.
_KEY_LOOKUPS = [("ier_inventory", "SnapshotDateKey", "ier_date", "DateKey"),
                ("ier_inventory", "WarehouseKey", "ier_warehouse", "WarehouseKey"),
                ("ier_inventory", "MedicineKey", "ier_medicine", "MedicineKey"),
                ("ier_inventory", "InventoryStatusKey", "ier_stock_status", "InventoryStatusKey"),
                ("ier_deliveries", "DeliveryDateKey", "ier_date", "DateKey"),
                ("ier_deliveries", "WarehouseKey", "ier_warehouse", "WarehouseKey"),
                ("ier_deliveries", "MedicineKey", "ier_medicine", "MedicineKey"),
                ("ier_deliveries", "ShipmentProfileKey", "ier_shipment_profile", "ShipmentProfileKey")]
POWERBI_CHECKS = {
    f"{fact}.{key} without a row in {dim}":
        f"SELECT COUNT(*) FROM gold.powerbi.{fact} WHERE {key} NOT IN (SELECT {dim_key} FROM gold.powerbi.{dim})"
    for fact, key, dim, dim_key in _KEY_LOOKUPS
}
POWERBI_CHECKS |= {
    "dimension keys that are not unique (a relationship needs one row per key)":
        """SELECT (SELECT COUNT(*) - COUNT(DISTINCT DateKey) FROM gold.powerbi.ier_date)
                + (SELECT COUNT(*) - COUNT(DISTINCT WarehouseKey) FROM gold.powerbi.ier_warehouse)
                + (SELECT COUNT(*) - COUNT(DISTINCT MedicineKey) FROM gold.powerbi.ier_medicine)
                + (SELECT COUNT(*) - COUNT(DISTINCT InventoryStatusKey) FROM gold.powerbi.ier_stock_status)
                + (SELECT COUNT(*) - COUNT(DISTINCT ShipmentProfileKey) FROM gold.powerbi.ier_shipment_profile)""",
    "Power BI column types other than text, whole number, double, date or timestamp (ODBC turns them into text)":
        """SELECT COUNT(*) FROM duckdb_columns()
           WHERE database_name = 'gold' AND schema_name = 'powerbi' AND starts_with(table_name, 'ier_')
             AND data_type NOT IN ('VARCHAR', 'BIGINT', 'INTEGER', 'DOUBLE', 'DATE', 'TIMESTAMP')""",
    # The same rules as the report's Stockout Risk % and Near-Expiry Value measures (latest day, no filters),
    # cross-checked against the summary tables, which are built by separate SQL.
    "stockout risk from the views differs from agg_warehouse_daily_summary":
        """WITH latest AS (SELECT MAX(SnapshotDateKey) AS k FROM gold.powerbi.ier_inventory),
                positions AS (
                    SELECT DISTINCT i.WarehouseKey, i.MedicineKey, s.StockStatus
                    FROM gold.powerbi.ier_inventory AS i
                    JOIN gold.powerbi.ier_stock_status AS s USING (InventoryStatusKey)
                    WHERE i.SnapshotDateKey = (SELECT k FROM latest))
           SELECT COUNT(*) FROM (
               -- NULLIF: with no inventory yet, 0 / 0 is NaN in DuckDB, which never matches the summary's NULL
               SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE StockStatus IN ('Stockout', 'Low Stock - Stockout Risk'))
                            / NULLIF(COUNT(*), 0), 1) AS pct FROM positions)
           WHERE pct IS DISTINCT FROM (
               SELECT ROUND(100.0 * SUM(StockoutRiskPositions) / SUM(Positions), 1)
               FROM gold.agg_warehouse_daily_summary
               WHERE SnapshotDateKey = (SELECT k FROM latest))""",
    "near-expiry value from the views differs from agg_expiry_risk_matrix":
        """WITH latest AS (SELECT MAX(SnapshotDateKey) AS k FROM gold.powerbi.ier_inventory)
           SELECT COUNT(*) FROM (
               SELECT COALESCE(SUM(i.StockValueUSD), 0) AS usd
               FROM gold.powerbi.ier_inventory AS i
               JOIN gold.powerbi.ier_stock_status AS s USING (InventoryStatusKey)
               WHERE i.SnapshotDateKey = (SELECT k FROM latest)
                 AND s.ExpiryBucket IN ('<=30 Days Critical', '31-60 Days Warning', '61-90 Days Watch'))
           WHERE ABS(usd - (
               SELECT COALESCE(SUM(AtRiskMfgCostUSD), 0) FROM gold.agg_expiry_risk_matrix
               WHERE ExpiryRiskBucket IN ('<=30 Days Critical', '31-60 Days Warning', '61-90 Days Watch')
                 AND SnapshotDateKey = (SELECT k FROM latest))) > 0.05""",
}


def refresh_summary_tables() -> dict[str, int]:
    """Rebuild the summary tables and the Power BI star-schema views, then check the views."""
    connection = connect(attach_silver=False)
    try:
        _run_sql_file(connection, "gold/optimization/02_ier_summary_tables.sql")
        _run_sql_file(connection, "gold/powerbi/02_ier_powerbi_views.sql")
        tables = ("agg_warehouse_daily_summary", "agg_expiry_risk_matrix", "agg_fefo_replenishment_month")
        counts = {t: _count(connection, f"gold.{t}") for t in tables}
        counts |= {v: _count(connection, f"gold.powerbi.{v}") for v in POWERBI_VIEWS}
        failed = {name: n for name, sql in POWERBI_CHECKS.items() if (n := connection.execute(sql).fetchone()[0])}
    finally:
        connection.close()
    LOGGER.info("Phase 2 summary tables and Power BI views: %s", counts)
    if failed:
        raise ValueError(f"Power BI view checks failed: {failed}")
    return counts


def export_for_powerbi() -> dict:
    """Phase 2 (IER) report files: warehouse/parquet/ier, copied to D:\\pharma-bi\\ier (see sdi.load.export_parquet_for_powerbi)."""
    return export_parquet_for_powerbi("ier", POWERBI_VIEWS)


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
