"""Build the Phase 4 IIC fact constellation (Gold) from the Phase 1, 2 and 3 Gold tables.

fact_inventory_position reads only Gold (no Silver), so it runs after the Phase 3 Gold load.
Each public function is one Airflow task.
"""

from __future__ import annotations

import logging

import duckdb

from pharma_dwh.gold.sdi.load import SQL_DIR, _count, _run_sql_file, export_parquet_for_powerbi
from pharma_dwh.gold.traceability.load import connect as connect_tci

LOGGER = logging.getLogger(__name__)
FACT = "fact_inventory_position"


def connect() -> duckdb.DuckDBPyConnection:
    connection = connect_tci(attach_silver=False)  # also creates the Phase 1 to 3 tables
    connection.execute((SQL_DIR / "gold" / "constellation" / "ddl" / "01_create_gold_constellation.sql").read_text())
    return connection


def build_dimensions() -> dict[str, int]:
    connection = connect()
    try:
        _run_sql_file(connection, "gold/constellation/load/01_load_dimensions.sql")
        counts = {"junk_replenishment_action": _count(connection, "gold.junk_replenishment_action")}
        LOGGER.info("Gold Phase 4 dimensions: %s", counts)
        return counts
    finally:
        connection.close()


def load_facts() -> dict[str, int]:
    connection = connect()
    try:
        before = _count(connection, f"gold.{FACT}")
        _run_sql_file(connection, "gold/constellation/load/02_load_facts.sql")
        rows = _count(connection, f"gold.{FACT}")
        result = {f"{FACT}_rows": rows, f"{FACT}_added": rows - before}
        LOGGER.info("Gold Phase 4 fact: %s", result)
        return result
    finally:
        connection.close()


LAST_DAY = f"(SELECT MAX(SnapshotDateKey) FROM gold.{FACT})"
# Each check returns the number of bad rows; anything above 0 fails the task.
CHECKS = {
    "fact_inventory_position is empty":
        f"SELECT CASE WHEN COUNT(*) = 0 THEN 1 ELSE 0 END FROM gold.{FACT}",
    "rows with an unknown key":
        f"SELECT COUNT(*) FROM gold.{FACT} WHERE -1 IN (SnapshotDateKey, WarehouseKey, MedicineKey, ReplenishmentActionKey)",
    "closing stock on the last day differs from fact_warehouse_inventory":
        f"""SELECT ABS((SELECT COALESCE(SUM(ClosingQuantityPacks), 0) FROM gold.fact_warehouse_inventory WHERE SnapshotDateKey = {LAST_DAY})
                     - (SELECT COALESCE(SUM(ClosingPacks), 0) FROM gold.{FACT} WHERE SnapshotDateKey = {LAST_DAY}))""",
    "negative stock, demand, safety stock or order":
        f"""SELECT COUNT(*) FROM gold.{FACT}
            WHERE ClosingPacks < 0 OR AvgDailyDemandPacks < 0 OR SafetyStockPacks < 0 OR RecommendedOrderPacks < 0""",
    "reorder point below safety stock":
        f"SELECT COUNT(*) FROM gold.{FACT} WHERE ReorderPointPacks < SafetyStockPacks",
    "sales trend outside 0.8 to 1.25":
        f"SELECT COUNT(*) FROM gold.{FACT} WHERE SalesTrendIndex NOT BETWEEN 0.8 AND 1.25",
    "order recommended for a position that is not Order or Transfer in":
        f"""SELECT COUNT(*) FROM gold.{FACT} AS p JOIN gold.junk_replenishment_action AS j USING (ReplenishmentActionKey)
            WHERE p.RecommendedOrderPacks > 0 AND j.Action NOT IN ('Order', 'Transfer in')""",
    "at-risk value above stock value":
        f"SELECT COUNT(*) FROM gold.{FACT} WHERE AtRiskValueUSD > StockValueUSD + 0.01",
}


def validate() -> dict[str, int]:
    connection = connect()
    try:
        results = {name: connection.execute(sql).fetchone()[0] for name, sql in CHECKS.items()}
    finally:
        connection.close()
    for name, bad_rows in results.items():
        LOGGER.info("Check %-70s bad rows: %s", name, bad_rows)
    failed = {name: n for name, n in results.items() if n != 0}
    if failed:
        raise ValueError(f"Gold Phase 4 validation failed: {failed}")
    return results


POWERBI_VIEWS = ("iic_position", "iic_demand_month", "iic_date", "iic_warehouse", "iic_medicine")
# 5 relationships: each fact key must find its dimension row.
_KEY_LOOKUPS = [("iic_position", "DateKey", "iic_date", "DateKey"),
                ("iic_position", "WarehouseKey", "iic_warehouse", "WarehouseKey"),
                ("iic_position", "MedicineKey", "iic_medicine", "MedicineKey"),
                ("iic_demand_month", "DateKey", "iic_date", "DateKey"),
                ("iic_demand_month", "MedicineKey", "iic_medicine", "MedicineKey")]
POWERBI_CHECKS = {
    f"{fact}.{key} without a row in {dim}":
        f"SELECT COUNT(*) FROM gold.powerbi.{fact} WHERE {key} NOT IN (SELECT {dim_key} FROM gold.powerbi.{dim})"
    for fact, key, dim, dim_key in _KEY_LOOKUPS
}
POWERBI_CHECKS |= {
    "dimension keys that are not unique":
        """SELECT (SELECT COUNT(*) - COUNT(DISTINCT DateKey) FROM gold.powerbi.iic_date)
                + (SELECT COUNT(*) - COUNT(DISTINCT WarehouseKey) FROM gold.powerbi.iic_warehouse)
                + (SELECT COUNT(*) - COUNT(DISTINCT MedicineKey) FROM gold.powerbi.iic_medicine)""",
    "Power BI column types other than text, whole number, double or date":
        """SELECT COUNT(*) FROM duckdb_columns()
           WHERE database_name = 'gold' AND schema_name = 'powerbi' AND starts_with(table_name, 'iic_')
             AND data_type NOT IN ('VARCHAR', 'BIGINT', 'INTEGER', 'DOUBLE', 'DATE')""",
    "position rows in the view differ from the fact":
        f"SELECT ABS((SELECT COUNT(*) FROM gold.powerbi.iic_position) - (SELECT COUNT(*) FROM gold.{FACT}))",
}


def refresh_powerbi_views() -> dict[str, int]:
    """Re-create the Power BI views, then check them."""
    connection = connect()
    try:
        _run_sql_file(connection, "gold/powerbi/04_iic_powerbi_views.sql")
        counts = {v: _count(connection, f"gold.powerbi.{v}") for v in POWERBI_VIEWS}
        failed = {name: n for name, sql in POWERBI_CHECKS.items() if (n := connection.execute(sql).fetchone()[0])}
    finally:
        connection.close()
    LOGGER.info("Phase 4 Power BI views: %s", counts)
    if failed:
        raise ValueError(f"Power BI view checks failed: {failed}")
    return counts


def export_for_powerbi() -> dict:
    """Phase 4 (IIC) report files: warehouse/parquet/iic (see sdi.load.export_parquet_for_powerbi)."""
    return export_parquet_for_powerbi("iic", POWERBI_VIEWS)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    build_dimensions()
    load_facts()
    validate()
    refresh_powerbi_views()
    export_for_powerbi()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
