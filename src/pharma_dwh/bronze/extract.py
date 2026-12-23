"""Run SQL-driven incremental ODS-to-Bronze extracts."""

from __future__ import annotations

import argparse
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from pharma_dwh.ingestion.ods import SOURCE_PREFIXES, connect_ods, repository_root

LOGGER = logging.getLogger(__name__)
SOURCE_TABLES = tuple(SOURCE_PREFIXES)
BRONZE_SQL_DIR = repository_root() / "sql" / "bronze"
SQL_FILENAMES = {
    "master_data": "01_extract_master_data.sql",
    "pharmacy_sales": "02_extract_pharmacy_sales.sql",
    "hospital_demand": "03_extract_hospital_demand.sql",
    "manufacturing_batch": "04_extract_manufacturing_batch.sql",
    "shipment_line": "05_extract_shipment_line.sql",
    "warehouse_inventory": "06_extract_warehouse_inventory.sql",
    "iot_reading": "07_extract_iot_reading.sql",
}
DDL_FILES = ("01_create_phase1_bronze.sql", "02_create_phase2_bronze.sql", "03_create_phase3_bronze.sql")


def _duckdb_path() -> Path:
    return Path(
        os.environ.get(
            "PHARMA_DUCKDB_BRONZE",
            Path(os.environ.get("PHARMA_DUCKDB_DIR", repository_root() / "warehouse"))
            / "bronze.duckdb",
        )
    )


def _connect_duckdb(path: Path) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(":memory:")
    connection.execute(
        "SET memory_limit = ?",
        [os.environ.get("DUCKDB_MEMORY_LIMIT", "2GB")],
    )
    connection.execute(
        "SET threads = ?",
        [int(os.environ.get("DUCKDB_THREADS", "2"))],
    )
    try:
        connection.execute("LOAD postgres")  # already installed, no internet needed
    except duckdb.Error:
        connection.execute("INSTALL postgres")
        connection.execute("LOAD postgres")
    dsn = os.environ.get("AIRFLOW_CONN_PHARMA_DWH_PG")
    if not dsn:
        raise RuntimeError("AIRFLOW_CONN_PHARMA_DWH_PG must be set")
    escaped_dsn = dsn.replace("'", "''")
    connection.execute(
        f"ATTACH '{escaped_dsn}' AS source_pg (TYPE postgres, READ_ONLY)"
    )
    escaped_path = str(path).replace("'", "''")
    connection.execute(f"ATTACH '{escaped_path}' AS bronze_db")
    return connection


def _apply_ddl(connection: duckdb.DuckDBPyConnection) -> None:
    for name in DDL_FILES:
        ddl_path = BRONZE_SQL_DIR / "ddl" / name
        if not ddl_path.is_file():
            raise FileNotFoundError(f"Bronze DDL not found: {ddl_path}")
        connection.execute(ddl_path.read_text(encoding="utf-8"))


def _successful_batches(
    connection: duckdb.DuckDBPyConnection, source_table: str
) -> list[tuple[str, str]]:
    return connection.execute(
        """
        SELECT batch_id::VARCHAR, source_file
        FROM source_pg.observability.batch_load_log
        WHERE source_table = ? AND status = 'succeeded'
        ORDER BY finished_at, batch_id
        """,
        [source_table],
    ).fetchall()


def _record_pg_status(
    pg_connection,
    *,
    source_table: str,
    source_batch_id: str,
    extract_batch_id: str,
    status: str,
    rows_extracted: int = 0,
    error_message: str | None = None,
) -> None:
    with pg_connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO observability.ods_extract_log (
                source_table, source_batch_id, extract_batch_id, status,
                rows_extracted, started_at, finished_at, error_message
            )
            VALUES (
                %s, %s, %s, %s, %s, clock_timestamp(),
                CASE WHEN %s IN ('succeeded', 'failed') THEN clock_timestamp() END,
                %s
            )
            ON CONFLICT (source_table, source_batch_id) DO UPDATE
            SET extract_batch_id = EXCLUDED.extract_batch_id,
                status = EXCLUDED.status,
                rows_extracted = EXCLUDED.rows_extracted,
                started_at = CASE
                    WHEN EXCLUDED.status = 'running'
                    THEN clock_timestamp()
                    ELSE observability.ods_extract_log.started_at
                END,
                finished_at = EXCLUDED.finished_at,
                error_message = EXCLUDED.error_message
            """,
            (
                source_table,
                source_batch_id,
                extract_batch_id,
                status,
                rows_extracted,
                status,
                error_message,
            ),
        )
    pg_connection.commit()


def _record_run(
    connection: duckdb.DuckDBPyConnection,
    extract_batch_id: str,
    *,
    batches: int,
    rows: int,
    status: str,
    error_message: str | None = None,
) -> None:
    connection.execute(
        """
        UPDATE bronze_db.metadata.extract_runs
        SET finished_at = ?, batches_extracted = ?, rows_extracted = ?,
            status = ?, error_message = ?
        WHERE extract_batch_id = ?
        """,
        [
            datetime.now(timezone.utc),
            batches,
            rows,
            status,
            error_message,
            extract_batch_id,
        ],
    )


def extract_all() -> dict[str, int]:
    extract_batch_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc)
    started_clock = time.perf_counter()
    pg_connection = connect_ods("phase1_ods_to_bronze")
    duckdb_connection = _connect_duckdb(_duckdb_path())
    batch_count = 0
    total_rows = 0
    run_started = False

    try:
        _apply_ddl(duckdb_connection)
        ddl_path = (
            repository_root() / "sql" / "ods" / "ddl" / "02_create_extract_log.sql"
        )
        with pg_connection.cursor() as cursor:
            cursor.execute(ddl_path.read_text(encoding="utf-8"))
        pg_connection.commit()

        duckdb_connection.execute(
            """
            INSERT INTO bronze_db.metadata.extract_runs
            VALUES (?, ?, NULL, 0, 0, 'running', NULL)
            """,
            [extract_batch_id, started_at],
        )
        duckdb_connection.commit()
        run_started = True

        for table_name in SOURCE_TABLES:
            source_table = f"ods.{table_name}"
            sql_path = BRONZE_SQL_DIR / "load" / SQL_FILENAMES[table_name]
            if not sql_path.is_file():
                raise FileNotFoundError(f"Bronze extraction SQL not found: {sql_path}")
            extract_sql = sql_path.read_text(encoding="utf-8")

            for source_batch_id, source_file in _successful_batches(
                duckdb_connection, source_table
            ):
                existing = duckdb_connection.execute(
                    """
                    SELECT extract_batch_id, row_count
                    FROM bronze_db.metadata.extracted_batches
                    WHERE source_table = ? AND source_batch_id = ?
                    """,
                    [source_table, source_batch_id],
                ).fetchone()
                if existing:
                    _record_pg_status(
                        pg_connection,
                        source_table=source_table,
                        source_batch_id=source_batch_id,
                        extract_batch_id=existing[0],
                        status="succeeded",
                        rows_extracted=existing[1],
                    )
                    continue

                _record_pg_status(
                    pg_connection,
                    source_table=source_table,
                    source_batch_id=source_batch_id,
                    extract_batch_id=extract_batch_id,
                    status="running",
                )
                try:
                    duckdb_connection.execute(
                        "SET VARIABLE source_batch_id = ?",
                        [source_batch_id],
                    )
                    duckdb_connection.execute(
                        "SET VARIABLE extract_batch_id = ?",
                        [extract_batch_id],
                    )
                    duckdb_connection.execute("BEGIN TRANSACTION")
                    duckdb_connection.execute(extract_sql)
                    row_count = duckdb_connection.execute(
                        """
                        SELECT row_count
                        FROM bronze_db.metadata.extracted_batches
                        WHERE source_table = ? AND source_batch_id = ?
                        """,
                        [source_table, source_batch_id],
                    ).fetchone()[0]
                    duckdb_connection.execute("COMMIT")
                except Exception as error:
                    duckdb_connection.execute("ROLLBACK")
                    _record_pg_status(
                        pg_connection,
                        source_table=source_table,
                        source_batch_id=source_batch_id,
                        extract_batch_id=extract_batch_id,
                        status="failed",
                        error_message=str(error),
                    )
                    raise

                _record_pg_status(
                    pg_connection,
                    source_table=source_table,
                    source_batch_id=source_batch_id,
                    extract_batch_id=extract_batch_id,
                    status="succeeded",
                    rows_extracted=row_count,
                )
                batch_count += 1
                total_rows += row_count
                LOGGER.info(
                    "Extracted %s rows from %s batch %s (%s)",
                    row_count,
                    source_table,
                    source_batch_id,
                    source_file,
                )

        _record_run(
            duckdb_connection,
            extract_batch_id,
            batches=batch_count,
            rows=total_rows,
            status="succeeded",
        )
        duration_ms = int((time.perf_counter() - started_clock) * 1000)
        LOGGER.info(
            "ODS to Bronze completed: %s batches, %s rows, %s ms",
            batch_count,
            total_rows,
            duration_ms,
        )
        return {"batches_extracted": batch_count, "rows_extracted": total_rows}
    except Exception as error:
        if run_started:
            _record_run(
                duckdb_connection,
                extract_batch_id,
                batches=batch_count,
                rows=total_rows,
                status="failed",
                error_message=str(error),
            )
        raise
    finally:
        duckdb_connection.execute("DETACH source_pg")
        duckdb_connection.execute("DETACH bronze_db")
        duckdb_connection.close()
        pg_connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Incrementally extract successful ODS batches into Bronze DuckDB."
    )
    parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    extract_all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
