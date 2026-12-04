"""Build the Phase 1 SDI star schema (Gold) from Silver.

Each public function is one Airflow task. Every task opens its own DuckDB
connection, attaches Silver read-only and Gold read-write, and closes them at
the end, so the file lock is released between tasks.
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

import duckdb

from pharma_dwh.ingestion.ods import repository_root

LOGGER = logging.getLogger(__name__)
SQL_DIR = Path(os.environ.get("PHARMA_SQL_DIR", repository_root() / "sql"))


def duckdb_path(layer: str) -> Path:
    default_dir = Path(os.environ.get("PHARMA_DUCKDB_DIR", repository_root() / "warehouse"))
    return Path(os.environ.get(f"PHARMA_DUCKDB_{layer.upper()}", default_dir / f"{layer}.duckdb"))


def connect_gold(attach_silver: bool = True) -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect(":memory:")
    connection.execute("SET memory_limit = ?", [os.environ.get("DUCKDB_MEMORY_LIMIT", "2GB")])
    connection.execute("SET threads = ?", [int(os.environ.get("DUCKDB_THREADS", "2"))])
    if attach_silver:
        silver = duckdb_path("silver")
        if not silver.is_file():
            raise FileNotFoundError(f"Silver database does not exist: {silver}; run the Silver DAG first")
        connection.execute(f"ATTACH '{silver}' AS silver_db (READ_ONLY)")
    gold = duckdb_path("gold")
    gold.parent.mkdir(parents=True, exist_ok=True)
    connection.execute(f"ATTACH '{gold}' AS gold")
    connection.execute((SQL_DIR / "gold" / "sdi" / "ddl" / "01_create_gold_sdi.sql").read_text())
    return connection


def _run_sql_file(connection: duckdb.DuckDBPyConnection, relative_path: str) -> None:
    sql = (SQL_DIR / relative_path).read_text()
    connection.execute("BEGIN TRANSACTION")
    try:
        connection.execute(sql)
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise


def _count(connection: duckdb.DuckDBPyConnection, table: str) -> int:
    return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def build_dimensions() -> dict[str, int]:
    connection = connect_gold()
    try:
        _run_sql_file(connection, "gold/sdi/load/01_load_dimensions.sql")
        tables = ["dim_date", "dim_location", "dim_pharmacy", "dim_hospital",
                  "dim_medicine", "junk_sales_profile", "junk_demand_status"]
        counts = {table: _count(connection, f"gold.{table}") for table in tables}
        LOGGER.info("Gold dimensions: %s", counts)
        return counts
    finally:
        connection.close()


def load_facts() -> dict[str, int]:
    connection = connect_gold()
    try:
        before = {t: _count(connection, f"gold.{t}") for t in ("fact_sales", "fact_hospital_demand")}
        _run_sql_file(connection, "gold/sdi/load/02_load_facts.sql")
        result = {}
        for table, old in before.items():
            new = _count(connection, f"gold.{table}")
            result[f"{table}_rows"] = new
            result[f"{table}_inserted"] = new - old
        LOGGER.info("Gold facts: %s", result)
        return result
    finally:
        connection.close()


# Each check returns the number of bad rows; anything above 0 fails the task.
CHECKS = {
    "fact_sales rows missing vs Silver":
        "SELECT (SELECT COUNT(*) FROM silver_db.silver.sales_transaction) - (SELECT COUNT(*) FROM gold.fact_sales)",
    "fact_hospital_demand rows missing vs Silver":
        "SELECT (SELECT COUNT(*) FROM silver_db.silver.hospital_demand) - (SELECT COUNT(*) FROM gold.fact_hospital_demand)",
    "fact_sales rows with unknown date/medicine/pharmacy/profile":
        "SELECT COUNT(*) FROM gold.fact_sales WHERE -1 IN (SalesDateKey, MedicineKey, PharmacyKey, SalesProfileKey)",
    "fact_sales hospital sales without a hospital version":
        """SELECT COUNT(*) FROM gold.fact_sales f
           JOIN silver_db.silver.sales_transaction s USING (SalesTransactionID)
           WHERE s.HospitalID IS NOT NULL AND f.HospitalKey = -1""",
    "fact_hospital_demand rows with an unknown key":
        "SELECT COUNT(*) FROM gold.fact_hospital_demand WHERE -1 IN (DemandMonthKey, HospitalKey, MedicineKey, PharmacyKey, DemandStatusKey)",
    "fact_sales rows with quantity or price <= 0":
        "SELECT COUNT(*) FROM gold.fact_sales WHERE QuantitySoldPacks <= 0 OR UnitRetailPriceUSD <= 0",
    "dim_medicine IDs without exactly one current version":
        "SELECT COUNT(*) FROM (SELECT MedicineID FROM gold.dim_medicine GROUP BY MedicineID HAVING COUNT(*) FILTER (WHERE IsCurrent) <> 1)",
    "dim_hospital IDs without exactly one current version":
        "SELECT COUNT(*) FROM (SELECT HospitalID FROM gold.dim_hospital GROUP BY HospitalID HAVING COUNT(*) FILTER (WHERE IsCurrent) <> 1)",
    "dim_medicine overlapping versions":
        """SELECT COUNT(*) FROM gold.dim_medicine a JOIN gold.dim_medicine b
           ON a.MedicineID = b.MedicineID AND a.MedicineKey < b.MedicineKey
           AND a.EffectiveFromDate <= b.EffectiveToDate AND b.EffectiveFromDate <= a.EffectiveToDate""",
}


def validate() -> dict[str, int]:
    connection = connect_gold()
    try:
        results = {name: connection.execute(sql).fetchone()[0] for name, sql in CHECKS.items()}
    finally:
        connection.close()
    for name, bad_rows in results.items():
        LOGGER.info("Check %-60s bad rows: %s", name, bad_rows)
    failed = {name: n for name, n in results.items() if n != 0}
    if failed:
        raise ValueError(f"Gold validation failed: {failed}")
    return results


def refresh_summary_tables() -> dict[str, int]:
    connection = connect_gold(attach_silver=False)
    try:
        _run_sql_file(connection, "gold/optimization/01_summary_tables.sql")
        _run_sql_file(connection, "gold/powerbi/01_create_powerbi_views.sql")  # the views the SDI report reads
        counts = {t: _count(connection, f"gold.{t}") for t in ("agg_sales_month", "agg_demand_month")}
        LOGGER.info("Summary tables: %s", counts)
        return counts
    finally:
        connection.close()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    build_dimensions()
    load_facts()
    validate()
    refresh_summary_tables()
    export_for_powerbi()
    return 0


def publish_for_powerbi() -> dict[str, str]:
    """Copy gold.duckdb to the Power BI folder (mounted at /opt/airflow/powerbi).

    Power BI reads its own copy, so it never locks the file the pipeline writes.
    A failed copy (folder missing, file open in Power BI) only logs a warning:
    the warehouse is already loaded, so the DAG run should not fail for it.
    """
    target_dir = Path(os.environ.get("PHARMA_POWERBI_DIR", "/opt/airflow/powerbi"))
    gold = duckdb_path("gold")
    try:
        connection = duckdb.connect(str(gold))
        connection.execute("CHECKPOINT")  # move everything from the WAL into the main file
        connection.close()
        temp = target_dir / "gold.duckdb.tmp"
        shutil.copyfile(gold, temp)
        (target_dir / "gold.duckdb.wal").unlink(missing_ok=True)
        os.replace(temp, target_dir / "gold.duckdb")
    except (OSError, duckdb.Error) as error:
        LOGGER.warning("Power BI copy skipped (%s). Close Power BI or copy the file by hand.", error)
        return {"status": "skipped", "reason": str(error)}
    LOGGER.info("Copied %s to %s", gold, target_dir)
    return {"status": "copied", "target": str(target_dir / "gold.duckdb")}


POWERBI_VIEWS = ("Sales", "Demand", "Date", "Medicine", "Pharmacy", "Hospital", "Channel", "Region")


def export_parquet_for_powerbi(folder: str, views: tuple[str, ...]) -> dict:
    """Write gold.powerbi views as Parquet files: the standard Power BI route for every phase.

    1. Main copy in the repo: warehouse/parquet/<folder>/<view>.parquet.
    2. Copy for Power BI: <PHARMA_POWERBI_DIR>/<folder>/ (D:\\pharma-bi\\<folder> on Windows), a local
       Windows folder that Power BI reads fast.
    Power BI reads a Parquet file and lets go of it, unlike the ODBC driver, which keeps gold.duckdb
    open. So the files can be replaced while the report is open: run the DAG, then click Refresh.
    Every file is written under a temporary name and then swapped in, so nobody reads half a file.
    A failure only logs a warning: the warehouse itself is already loaded.
    """
    repo_dir = Path(os.environ.get("PHARMA_DUCKDB_DIR", repository_root() / "warehouse")) / "parquet" / folder
    powerbi_dir = Path(os.environ.get("PHARMA_POWERBI_DIR", "/opt/airflow/powerbi")) / folder
    try:
        repo_dir.mkdir(parents=True, exist_ok=True)
        connection = duckdb.connect(":memory:")
        try:
            connection.execute(f"ATTACH '{duckdb_path('gold')}' AS gold (READ_ONLY)")
            rows = {}
            for view in views:
                temp = repo_dir / f"{view}.parquet.tmp"
                connection.execute(f'COPY (SELECT * FROM gold.powerbi."{view}") TO \'{temp}\' (FORMAT parquet)')
                os.replace(temp, repo_dir / f"{view}.parquet")
                rows[view] = _count(connection, f'gold.powerbi."{view}"')
        finally:
            connection.close()
    except (OSError, duckdb.Error) as error:
        LOGGER.warning("Parquet export to %s skipped (%s). Run the DAG again.", repo_dir, error)
        return {"status": "skipped", "reason": str(error)}
    LOGGER.info("Wrote Parquet files to %s: %s", repo_dir, rows)

    try:
        powerbi_dir.mkdir(parents=True, exist_ok=True)
        for view in views:
            temp = powerbi_dir / f"{view}.parquet.tmp"
            shutil.copyfile(repo_dir / f"{view}.parquet", temp)
            os.replace(temp, powerbi_dir / f"{view}.parquet")
        powerbi_copy = "copied"
        LOGGER.info("Copied the Parquet files to %s", powerbi_dir)
    except OSError as error:
        powerbi_copy = f"skipped ({error})"
        LOGGER.warning("Parquet copy to the Power BI folder %s skipped (%s). Run the DAG again.", powerbi_dir, error)
    return {"rows": rows, "repo_folder": str(repo_dir), "powerbi_copy": powerbi_copy}


def export_for_powerbi() -> dict:
    """Phase 1 (SDI) report files: warehouse/parquet/sdi, copied to D:\\pharma-bi\\sdi."""
    return export_parquet_for_powerbi("sdi", POWERBI_VIEWS)


if __name__ == "__main__":
    raise SystemExit(main())
