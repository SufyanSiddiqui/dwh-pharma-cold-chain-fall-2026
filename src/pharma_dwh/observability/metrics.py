"""Data-engineering metrics for the Grafana dashboards.

Grafana only reads Postgres, so these tasks measure the DuckDB side and write
the numbers into Postgres tables in the observability schema:

* run_analytical_queries  -> observability.query_log        (Query dashboard)
* record_storage_snapshot -> observability.storage_snapshot (Storage dashboard)
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from pharma_dwh.gold.sdi.load import SQL_DIR, duckdb_path
from pharma_dwh.ingestion.ods import connect_ods

LOGGER = logging.getLogger(__name__)
QUERY_DIR = SQL_DIR / "gold" / "sdi" / "queries"


def _apply_metrics_ddl(pg) -> None:
    with pg.cursor() as cursor:
        cursor.execute((SQL_DIR / "observability" / "01_create_de_metrics.sql").read_text())
    pg.commit()


# ---------------------------------------------------------------- query layer
def run_analytical_queries(triggered_by: str = "airflow", query_dir: Path = QUERY_DIR) -> dict[str, int]:
    """Run every SQL file in query_dir (default sql/gold/sdi/queries), time it, and log it to Postgres."""
    run_id = str(uuid.uuid4())
    rows = []
    connection = duckdb.connect(":memory:")
    try:
        connection.execute(f"ATTACH '{duckdb_path('gold')}' AS gold (READ_ONLY)")
        for path in sorted(query_dir.glob("*.sql")):
            name = path.stem.removesuffix("_summary")
            variant = "summary" if path.stem.endswith("_summary") else "base"
            executed_at = datetime.now(timezone.utc)
            start = time.perf_counter()
            try:
                result = connection.execute(path.read_text()).fetchall()
                status, row_count, error = "succeeded", len(result), None
            except duckdb.Error as exc:
                status, row_count, error = "failed", None, str(exc)[:1000]
            duration_ms = (time.perf_counter() - start) * 1000
            rows.append((run_id, name, variant, executed_at, duration_ms, row_count, status, error, triggered_by))
            LOGGER.info("%-30s %-8s %8.1f ms  %s", name, variant, duration_ms, status)
    finally:
        connection.close()

    pg = connect_ods("de-metrics-query-runner")
    try:
        _apply_metrics_ddl(pg)
        with pg.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO observability.query_log
                   (run_id, query_name, query_variant, executed_at, duration_ms,
                    row_count, status, error_message, triggered_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                rows,
            )
        pg.commit()
    finally:
        pg.close()

    failed = sum(1 for row in rows if row[6] == "failed")
    if rows and failed == len(rows):
        raise RuntimeError("Every analytical query failed; see observability.query_log")
    return {"queries": len(rows), "failed": failed}


# ---------------------------------------------------------------- storage
# Date column used for the date-coverage metric (expression over the table)
DATE_COLUMNS = {
    ("silver", "sales_transaction"): '"SalesDate"',
    ("silver", "hospital_demand"): '"DemandMonth"',
    ("gold", "fact_sales"): "CAST(strptime(CAST(NULLIF(SalesDateKey, -1) AS VARCHAR), '%Y%m%d') AS DATE)",
    ("gold", "fact_hospital_demand"): "CAST(strptime(CAST(NULLIF(DemandMonthKey, -1) AS VARCHAR), '%Y%m%d') AS DATE)",
    ("silver", "warehouse_inventory"): '"SnapshotDate"',
    ("silver", "shipment_line"): '"ActualDeliveryDate"',
    ("silver", "manufacturing_batch"): '"ActualCompletionDate"',
    ("gold", "fact_warehouse_inventory"): "CAST(strptime(CAST(NULLIF(SnapshotDateKey, -1) AS VARCHAR), '%Y%m%d') AS DATE)",
    ("gold", "fact_manufacturer_delivery"):
        "CAST(strptime(CAST(NULLIF(ActualDeliveryDateKey, -1) AS VARCHAR), '%Y%m%d') AS DATE)",
    ("gold", "fact_manufacturing_batch"):
        "CAST(strptime(CAST(NULLIF(ActualCompletionDateKey, -1) AS VARCHAR), '%Y%m%d') AS DATE)",
    ("silver", "iot_reading"): 'CAST("EventTimestampUTC" AS DATE)',
    ("gold", "fact_iot_reading"): "CAST(EventTimestampUTC AS DATE)",
}


def source_domain(table_name: str) -> str:
    name = table_name.lower()
    if any(word in name for word in ("iot", "thermal", "device", "zone", "carrier", "trace", "excursion", "reading")):
        return "07 IoT / traceability"
    if "manufactur" in name or "plant" in name or "batch_quality" in name:
        return "02 Manufacturing"
    if "shipment" in name or "delivery" in name:
        return "03 Manufacturer delivery"
    if "warehouse" in name or "inventory" in name or "expiry" in name or "fefo" in name:
        return "04 Warehouse inventory"
    if "master" in name or "medicine" in name:
        return "01 Master data"
    if "sales" in name or "pharmacy" in name:
        return "05 Pharmacy sales"
    if "hospital" in name or "demand" in name:
        return "06 Hospital demand"
    if "date" in name or "location" in name:
        return "Shared (calendar, location)"
    return "Pipeline metadata"


def _duckdb_rows(layer: str) -> list[tuple]:
    """(layer, table, domain, rows, size_mb, min_date, max_date, months) for one DuckDB file."""
    path = duckdb_path(layer)
    if not path.is_file():
        return []
    rows = [(layer, "(database file)", "All", None, round(path.stat().st_size / 1024 / 1024, 3), None, None, None)]
    connection = duckdb.connect(":memory:")
    try:
        connection.execute(f"ATTACH '{path}' AS db (READ_ONLY)")
        tables = connection.execute(
            "SELECT schema_name, table_name FROM duckdb_tables() WHERE database_name = 'db' ORDER BY 1, 2"
        ).fetchall()
        block_size = connection.execute(
            "SELECT block_size FROM pragma_database_size() WHERE database_name = 'db'"
        ).fetchone()[0]
        for schema, table in tables:
            full_name = f'db."{schema}"."{table}"'
            count = connection.execute(f"SELECT COUNT(*) FROM {full_name}").fetchone()[0]
            # table size = storage blocks used by the table x block size (256 KB)
            blocks = connection.execute(
                f"SELECT COUNT(DISTINCT block_id) FROM pragma_storage_info('db.{schema}.{table}') WHERE block_id >= 0"
            ).fetchone()[0]
            size_mb = round(blocks * block_size / 1024 / 1024, 3)
            min_date = max_date = months = None
            date_expr = DATE_COLUMNS.get((layer, table))
            if date_expr:
                min_date, max_date, months = connection.execute(
                    f"SELECT MIN({date_expr}), MAX({date_expr}), "
                    f"COUNT(DISTINCT date_trunc('month', {date_expr})) FROM {full_name}"
                ).fetchone()
            label = table if schema in ("main", layer) else f"{schema}.{table}"
            rows.append((layer, label, source_domain(table), count, size_mb, min_date, max_date, months))
    finally:
        connection.close()
    return rows


def record_storage_snapshot() -> dict[str, int]:
    """Row counts, sizes (MB) and date coverage of every layer, written to Postgres."""
    snapshot_id = str(uuid.uuid4())
    snapshot_at = datetime.now(timezone.utc)
    rows = []
    for layer in ("bronze", "silver", "gold"):
        rows.extend(_duckdb_rows(layer))

    pg = connect_ods("de-metrics-storage")
    try:
        _apply_metrics_ddl(pg)
        with pg.cursor() as cursor:
            # ODS tables in Postgres: exact size on disk from the catalog
            cursor.execute(
                """SELECT c.relname, pg_total_relation_size(c.oid)
                   FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'ods' AND c.relkind = 'r' ORDER BY 1"""
            )
            for table, size_bytes in cursor.fetchall():
                cursor.execute(f'SELECT COUNT(*) FROM ods."{table}"')
                count = cursor.fetchone()[0]
                rows.append(("ods", table, source_domain(table), count,
                             round(size_bytes / 1024 / 1024, 3), None, None, None))
            cursor.execute("SELECT pg_database_size(current_database())")
            rows.append(("ods", "(database file)", "All", None,
                         round(cursor.fetchone()[0] / 1024 / 1024, 3), None, None, None))

            cursor.executemany(
                """INSERT INTO observability.storage_snapshot
                   (snapshot_id, snapshot_at, layer, table_name, source_domain, row_count,
                    size_mb, min_date, max_date, distinct_months)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                [(snapshot_id, snapshot_at, *row) for row in rows],
            )
        pg.commit()
    finally:
        pg.close()
    LOGGER.info("Storage snapshot %s: %s rows", snapshot_id, len(rows))
    return {"tables": len(rows)}
