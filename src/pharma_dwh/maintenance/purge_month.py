"""Delete generated month(s) from the pipeline: Gold -> Silver -> Bronze (and optionally the ODS).

Pause the phase1_* and phase2_* DAGs first (DuckDB allows one writer), then run inside the stack:

    docker compose exec airflow-scheduler python -m pharma_dwh.maintenance.purge_month 2026-12
    docker compose exec airflow-scheduler python -m pharma_dwh.maintenance.purge_month 2026-03 --and-later --ods

Without --ods the month stays in the ODS, so the next phase1_ods_bronze_silver run loads it again
(handy to rebuild a month). With --ods the month is also deleted from the ODS and its .xlsx files are
removed from landing/, archive/ and rejected/, so it is gone for good and generate_batch can create it again.

Only the newest month can be deleted (or a month together with every later one: --and-later),
because later months can still point at the medicine/hospital versions a month created.
The script is safe to run again if it stops half way.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import duckdb

from pharma_dwh.common.config import get_settings
from pharma_dwh.gold.inventory import load as ier
from pharma_dwh.gold.sdi.load import SQL_DIR, duckdb_path, publish_for_powerbi
from pharma_dwh.gold.sdi.load import export_for_powerbi as sdi_export_for_powerbi
from pharma_dwh.ingestion.ods import SOURCE_PREFIXES, connect_ods
from pharma_dwh.silver.transform import rebuild_derived

# Gold facts that are deleted through the Silver rows of the month's files (their natural key)
FACTS_BY_SILVER_ROWS = {
    "fact_warehouse_inventory": ("warehouse_inventory", ["InventorySnapshotID"]),
    "fact_manufacturer_delivery": ("shipment_line", ["ShipmentID", "ShipmentLineNumber"]),
    "fact_manufacturing_batch": ("manufacturing_batch", ["ManufacturingOrderID"]),
    "fact_iot_reading": ("iot_reading", ["SensorReadingID"]),
    "fact_lot_trace": ("warehouse_inventory", ["WarehouseLotID"]),   # rebuilt for every lot on the next load
}
# Facts that point at each SCD2 dimension (a version can only go when no fact uses it)
SCD2_FACTS = {
    "dim_medicine": ("fact_sales", "fact_hospital_demand", *(f for f in FACTS_BY_SILVER_ROWS if f != "fact_iot_reading")),
    "dim_hospital": ("fact_sales", "fact_hospital_demand"),
}
# SCD1 rows that keep the lineage of the LATEST file that mentioned them: deleting by file
# would also remove members that existed before that month, so they are left alone
KEEP_LATEST_ONLY = {"pharmacy"}
PERIOD_IN_NAME = re.compile(r"_(\d{4}-\d{2})\.xlsx")

# Recalculate EffectiveToDate / IsCurrent after versions were removed (same rule as the Gold load)
RECLOSE_SQL = """
UPDATE gold.{dim} AS g
SET EffectiveToDate = n.to_date, IsCurrent = n.is_current
FROM (
    SELECT {key},
        COALESCE(CAST(LEAD(EffectiveFromDate) OVER w - INTERVAL 1 DAY AS DATE), DATE '9999-12-31') AS to_date,
        LEAD(EffectiveFromDate) OVER w IS NULL AS is_current
    FROM gold.{dim}
    WHERE {key} <> -1
    WINDOW w AS (PARTITION BY {natural_key} ORDER BY EffectiveFromDate)
) AS n
WHERE g.{key} = n.{key}
  AND (g.EffectiveToDate IS DISTINCT FROM n.to_date OR g.IsCurrent IS DISTINCT FROM n.is_current);
"""


def file_names(period: str) -> dict[str, str]:
    """ODS table -> the workbook name generate_batch writes for that month."""
    return {table: f"{prefix}{period}.xlsx" for table, prefix in SOURCE_PREFIXES.items()}


def connect(path: Path, alias: str) -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect(":memory:")
    connection.execute(f"ATTACH '{path}' AS {alias}")
    return connection


def lineage_tables(connection, database: str, schema: str) -> list[str]:
    """Tables that keep the source file name of every row (_source_file), so any phase is covered."""
    return [row[0] for row in connection.execute(
        """SELECT table_name FROM duckdb_columns()
           WHERE database_name = ? AND schema_name = ? AND column_name = '_source_file'
           ORDER BY table_name""", [database, schema]).fetchall() if row[0] not in KEEP_LATEST_ONLY]


def existing_tables(connection, database: str, schema: str = "main") -> set[str]:
    return {row[0] for row in connection.execute(
        "SELECT table_name FROM duckdb_tables() WHERE database_name = ? AND schema_name = ?",
        [database, schema]).fetchall()}


def delete(connection, table: str, where: str, params=None) -> int:
    """Delete matching rows and return how many there were (works for DuckDB and psycopg2)."""
    count = connection.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", params or []).fetchone()[0]
    connection.execute(f"DELETE FROM {table} WHERE {where}", params or [])
    return count


def months_present(pg, settings) -> set[str]:
    """Every generated month still known to the ODS load log or the data folders."""
    with pg.cursor() as cursor:
        cursor.execute("SELECT source_file FROM observability.batch_load_log")
        names = [row[0] for row in cursor.fetchall()]
    for folder in (settings.landing_batch_dir, settings.archive_dir, settings.rejected_dir):
        names += [path.name for path in folder.glob("*.xlsx")]
    return {match.group(1) for name in names if (match := PERIOD_IN_NAME.search(name))}


def purge_gold(period: str, names: dict[str, str]) -> dict[str, int]:
    gold = duckdb_path("gold")
    if not gold.is_file():
        return {}
    first_day = f"{period}-01"
    connection = connect(gold, "gold")
    silver = duckdb_path("silver")
    if silver.is_file():
        connection.execute(f"ATTACH '{silver}' AS silver_db (READ_ONLY)")
    counts = {}
    try:
        gold_tables = existing_tables(connection, "gold")
        silver_tables = existing_tables(connection, "silver_db", "silver") if silver.is_file() else set()
        connection.execute("BEGIN TRANSACTION")
        # generated sales and demand are always dated inside their own month
        month = (f"BETWEEN CAST(strftime(DATE '{first_day}', '%Y%m%d') AS INTEGER) "
                 f"AND CAST(strftime(last_day(DATE '{first_day}'), '%Y%m%d') AS INTEGER)")
        counts["fact_sales"] = delete(connection, "gold.fact_sales", f"SalesDateKey {month}")
        counts["fact_hospital_demand"] = delete(connection, "gold.fact_hospital_demand", f"DemandMonthKey {month}")
        # Phase 2 facts: the rows that came from this month's files, found through Silver
        # (a manufacturing order that a later file updated belongs to that later file)
        for fact, (silver_table, keys) in FACTS_BY_SILVER_ROWS.items():
            if fact in gold_tables and silver_table in silver_tables:
                match = " AND ".join(f"s.{key} = {fact}.{key}" for key in keys)
                counts[fact] = delete(connection, f"gold.{fact}", f"""EXISTS (
                    SELECT 1 FROM silver_db.silver.{silver_table} AS s
                    WHERE {match} AND list_contains(?::VARCHAR[], s._source_file))""", [list(names.values())])
        if "fact_thermal_exposure_hourly" in gold_tables:  # hours whose readings were all removed
            counts["fact_thermal_exposure_hourly"] = delete(connection, "gold.fact_thermal_exposure_hourly", """NOT EXISTS (
                SELECT 1 FROM gold.fact_iot_reading AS r WHERE r.ReadingDateKey = fact_thermal_exposure_hourly.ExposureDateKey
                  AND r.TimeOfDayKey = fact_thermal_exposure_hourly.TimeOfDayKey
                  AND r.DeviceKey = fact_thermal_exposure_hourly.DeviceKey)""")
        # versions that started this month (price changes in the master file, bed changes in demand)
        for dim, key, natural_key in (("dim_medicine", "MedicineKey", "MedicineID"),
                                      ("dim_hospital", "HospitalKey", "HospitalID")):
            facts = [fact for fact in SCD2_FACTS[dim] if fact in gold_tables]
            still_used = sum(connection.execute(f"""
                SELECT COUNT(*) FROM gold.{fact}
                WHERE {key} IN (SELECT {key} FROM gold.{dim} WHERE EffectiveFromDate = DATE '{first_day}')"""
                ).fetchone()[0] for fact in facts)
            if still_used:
                raise RuntimeError(
                    f"{still_used} Gold fact rows from other months still use {dim} versions from {period}; "
                    "delete the later months first (--and-later)")
            counts[dim] = delete(connection, f"gold.{dim}", f"EffectiveFromDate = DATE '{first_day}'")
            connection.execute(RECLOSE_SQL.format(dim=dim, key=key, natural_key=natural_key))
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()
    return counts


def refresh_gold_summaries() -> None:
    gold = duckdb_path("gold")
    if not gold.is_file():
        return
    connection = connect(gold, "gold")
    try:
        connection.execute((SQL_DIR / "gold" / "optimization" / "01_summary_tables.sql").read_text())
        phase2 = "fact_warehouse_inventory" in existing_tables(connection, "gold")
    finally:
        connection.close()
    if phase2:
        ier.refresh_summary_tables()  # Phase 2 summaries + Power BI views, with their checks


def batch_ids(pg, names: dict[str, str]) -> list[str]:
    """Batch ids of the month's files, from the ODS load log and from Bronze (if Bronze still has rows)."""
    with pg.cursor() as cursor:
        cursor.execute(
            "SELECT batch_id::text FROM observability.batch_load_log WHERE source_file = ANY(%s)",
            (list(names.values()),),
        )
        ids = {row[0] for row in cursor.fetchall()}
    bronze = duckdb_path("bronze")
    if bronze.is_file():
        connection = connect(bronze, "bronze_db")
        try:
            for table in lineage_tables(connection, "bronze_db", "bronze"):
                ids |= {row[0] for row in connection.execute(
                    f'SELECT DISTINCT "_source_batch_id" FROM bronze_db.bronze.{table} '
                    'WHERE list_contains(?::VARCHAR[], "_source_file")', [list(names.values())]).fetchall()}
        finally:
            connection.close()
    return sorted(ids)


def purge_silver(names: dict[str, str], ids: list[str]) -> dict[str, int]:
    silver = duckdb_path("silver")
    if not silver.is_file():
        return {}
    connection = connect(silver, "silver_db")
    counts = {}
    try:
        connection.execute("BEGIN TRANSACTION")
        for table in lineage_tables(connection, "silver_db", "silver"):
            counts[table] = delete(connection, f"silver_db.silver.{table}",
                                   'list_contains(?::VARCHAR[], "_source_file")', [list(names.values())])
        counts["quarantine_rows"] = delete(
            connection, "silver_db.silver.quarantine_rows", "list_contains(?, source_file)", [list(names.values())])
        for table in ("dq_warnings", "processed_bronze_batches"):
            counts[table] = delete(
                connection, f"silver_db.silver.{table}", "list_contains(?::VARCHAR[], source_batch_id)", [ids])
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        connection.close()
        raise
    try:
        if "inventory_position" in existing_tables(connection, "silver_db", "silver"):
            rebuild_derived(connection)  # stock positions are calculated from all remaining rows
    finally:
        connection.close()
    return counts


def purge_bronze(names: dict[str, str], ids: list[str]) -> dict[str, int]:
    bronze = duckdb_path("bronze")
    if not bronze.is_file():
        return {}
    connection = connect(bronze, "bronze_db")
    counts = {}
    try:
        connection.execute("BEGIN TRANSACTION")
        for table in lineage_tables(connection, "bronze_db", "bronze"):
            counts[table] = delete(connection, f"bronze_db.bronze.{table}",
                                   'list_contains(?::VARCHAR[], "_source_file")', [list(names.values())])
        counts["extracted_batches"] = delete(
            connection, "bronze_db.metadata.extracted_batches", "list_contains(?::VARCHAR[], source_batch_id)", [ids])
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()
    return counts


def purge_ods(pg, names: dict[str, str], ids: list[str]) -> dict[str, int]:
    counts = {}
    try:
        with pg.cursor() as cursor:
            for table, name in names.items():
                cursor.execute(f'DELETE FROM ods.{table} WHERE "_source_file" = %s', (name,))
                counts[f"ods.{table}"] = cursor.rowcount
            cursor.execute("SELECT to_regclass('observability.ods_extract_log') IS NOT NULL")
            if cursor.fetchone()[0]:
                cursor.execute("DELETE FROM observability.ods_extract_log WHERE source_batch_id::text = ANY(%s)", (ids,))
                counts["ods_extract_log"] = cursor.rowcount
            # without this the API would skip the same file as "already loaded" if the month is generated again
            cursor.execute("DELETE FROM observability.batch_load_log WHERE source_file = ANY(%s)", (list(names.values()),))
            counts["batch_load_log"] = cursor.rowcount
        pg.commit()
    except Exception:
        pg.rollback()
        raise
    return counts


def delete_files(period: str, settings) -> list[str]:
    removed = []
    for folder in (settings.landing_batch_dir, settings.archive_dir, settings.rejected_dir):
        for path in list(folder.glob(f"*_{period}.xlsx")) + list(folder.glob(f"*_{period}.xlsx.tmp")):
            path.unlink()
            removed.append(str(path))
    return removed


def main() -> int:
    parser = argparse.ArgumentParser(description="Delete generated month(s) from Gold, Silver and Bronze (and the ODS).")
    parser.add_argument("period", help="month to delete, e.g. 2026-12")
    parser.add_argument("--and-later", action="store_true", help="also delete every month after it")
    parser.add_argument("--ods", action="store_true", help="also delete it from the ODS and delete its .xlsx files")
    args = parser.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2}", args.period):
        parser.error("period must look like 2026-12")

    settings = get_settings()
    pg = connect_ods("purge_month")
    try:
        present = months_present(pg, settings)
        periods = sorted({p for p in present if p >= args.period} | {args.period}, reverse=True)
        if not args.and_later:
            later = periods[:-1]
            if later:
                parser.error(f"later months still exist ({', '.join(sorted(later))}); "
                             "delete them first or add --and-later")
            periods = [args.period]

        for period in periods:  # newest first
            names = file_names(period)
            ids = batch_ids(pg, names)
            print(f"== {period}")
            print("  gold:  ", purge_gold(period, names))
            print("  silver:", purge_silver(names, ids))
            print("  bronze:", purge_bronze(names, ids))
            if args.ods:
                print("  ods:   ", purge_ods(pg, names, ids))
                print("  files: ", delete_files(period, settings) or "none")
    finally:
        pg.close()

    refresh_gold_summaries()
    publish_for_powerbi()
    sdi_export_for_powerbi()
    ier.export_for_powerbi()
    if not args.ods:
        print("Note: the ODS still has these months, so the next phase1_ods_bronze_silver run loads them again.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
