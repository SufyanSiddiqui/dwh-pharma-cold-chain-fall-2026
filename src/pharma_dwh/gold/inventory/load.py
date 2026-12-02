"""Build the Phase 2 IER star schema (Gold) from Silver.

Runs after the Phase 1 Gold load (it reuses dim_date, dim_location and the
dim_medicine versions). Each public function is one Airflow task.
"""

from __future__ import annotations

import logging

import duckdb

from pharma_dwh.gold.sdi.load import SQL_DIR, _count, _run_sql_file, connect_gold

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


POWERBI_TABLES = ("ier_filter_warehouse", "ier_filter_cold_chain", "ier_freshness", "ier_kpi_cards",
                  "ier_stock_status_by_warehouse", "ier_expiry_value_by_bucket", "ier_fefo_wastage_trend",
                  "ier_top_near_expiry_medicines", "ier_attention_positions", "ier_attention_lots")
SCOPES = "(SELECT COUNT(*) FROM gold.powerbi.ier_filter_warehouse) * (SELECT COUNT(*) FROM gold.powerbi.ier_filter_cold_chain)"
# The report has no DAX, so these tables must be exactly right: one row per scope, totals that add up.
POWERBI_CHECKS = {
    "ier_kpi_cards: not exactly one row per warehouse x cold-chain scope":
        f"SELECT ABS((SELECT COUNT(DISTINCT (WarehouseScope, ColdChainScope)) FROM gold.powerbi.ier_kpi_cards) - {SCOPES})"
        " + (SELECT COUNT(*) - COUNT(DISTINCT (WarehouseScope, ColdChainScope)) FROM gold.powerbi.ier_kpi_cards)",
    "ier_expiry_value_by_bucket: not 3 buckets per scope":
        f"SELECT ABS((SELECT COUNT(*) FROM gold.powerbi.ier_expiry_value_by_bucket) - 3 * {SCOPES})",
    "ier_fefo_wastage_trend: not 12 months per scope":
        f"SELECT ABS((SELECT COUNT(*) FROM gold.powerbi.ier_fefo_wastage_trend) - 12 * {SCOPES})",
    "ier_expiry_value_by_bucket: 'All warehouses' differs from the sum of the warehouses":
        """SELECT COUNT(*) FROM (
               SELECT ColdChainScope, ExpiryBucket,
                      SUM(AtRiskValueUSD) FILTER (WHERE WarehouseScope = 'All warehouses') AS all_value,
                      SUM(AtRiskValueUSD) FILTER (WHERE WarehouseScope <> 'All warehouses') AS sum_value
               FROM gold.powerbi.ier_expiry_value_by_bucket GROUP BY ALL)
           WHERE ABS(all_value - sum_value) > 0.05""",
    "ier_stock_status_by_warehouse: shares of a warehouse do not add up to 100%":
        """SELECT COUNT(*) FROM (
               SELECT ColdChainScope, Warehouse, SUM(SharePct) AS total, SUM(Positions) AS positions
               FROM gold.powerbi.ier_stock_status_by_warehouse GROUP BY ALL)
           WHERE positions > 0 AND ABS(total - 100) > 0.3""",
    "ier_top_near_expiry_medicines: more than 10 rows in a scope":
        """SELECT COUNT(*) FROM (SELECT WarehouseScope, ColdChainScope FROM gold.powerbi.ier_top_near_expiry_medicines
                                 GROUP BY ALL HAVING COUNT(*) > 10)""",
    "Power BI column types other than text, whole number, double, date or timestamp (ODBC turns them into text)":
        """SELECT COUNT(*) FROM duckdb_columns()
           WHERE database_name = 'gold' AND schema_name = 'powerbi' AND starts_with(table_name, 'ier_')
             AND data_type NOT IN ('VARCHAR', 'BIGINT', 'INTEGER', 'DOUBLE', 'DATE', 'TIMESTAMP')""",
    # cross-checks against the summary tables, which are built by separate SQL
    "ier_kpi_cards: total stockout risk differs from agg_warehouse_daily_summary":
        """SELECT COUNT(*) FROM gold.powerbi.ier_kpi_cards
           WHERE WarehouseScope = 'All warehouses' AND ColdChainScope = 'All medicines'
             AND StockoutRiskPct IS DISTINCT FROM (
                 SELECT ROUND(100.0 * SUM(StockoutRiskPositions) / SUM(Positions), 1)
                 FROM gold.agg_warehouse_daily_summary
                 WHERE SnapshotDateKey = (SELECT MAX(SnapshotDateKey) FROM gold.agg_warehouse_daily_summary))""",
    "ier_kpi_cards: total near-expiry value differs from agg_expiry_risk_matrix":
        """SELECT COUNT(*) FROM gold.powerbi.ier_kpi_cards
           WHERE WarehouseScope = 'All warehouses' AND ColdChainScope = 'All medicines'
             AND ABS(NearExpiryValueUSD - (
                 SELECT COALESCE(SUM(AtRiskMfgCostUSD), 0) FROM gold.agg_expiry_risk_matrix
                 WHERE ExpiryRiskBucket IN ('<=30 Days Critical', '31-60 Days Warning', '61-90 Days Watch')
                   AND SnapshotDateKey = (SELECT MAX(SnapshotDateKey) FROM gold.agg_expiry_risk_matrix))) > 0.05""",
}


def refresh_summary_tables() -> dict[str, int]:
    """Rebuild the summary tables and the Power BI tables (one per visual), then check the Power BI tables."""
    connection = connect(attach_silver=False)
    try:
        _run_sql_file(connection, "gold/optimization/02_ier_summary_tables.sql")
        _run_sql_file(connection, "gold/powerbi/02_ier_powerbi_tables.sql")
        tables = ("agg_warehouse_daily_summary", "agg_expiry_risk_matrix", "agg_fefo_replenishment_month")
        counts = {t: _count(connection, f"gold.{t}") for t in tables}
        counts |= {t: _count(connection, f"gold.powerbi.{t}") for t in POWERBI_TABLES}
        failed = {name: n for name, sql in POWERBI_CHECKS.items() if (n := connection.execute(sql).fetchone()[0])}
    finally:
        connection.close()
    LOGGER.info("Phase 2 summary and Power BI tables: %s", counts)
    if failed:
        raise ValueError(f"Power BI table checks failed: {failed}")
    return counts


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    build_dimensions()
    load_facts()
    validate()
    refresh_summary_tables()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
