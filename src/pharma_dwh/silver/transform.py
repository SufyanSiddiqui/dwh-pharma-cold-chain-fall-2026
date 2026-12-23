"""Run SQL-driven incremental Bronze-to-Silver transformations."""

from __future__ import annotations

import argparse
import logging
import os
import uuid
from pathlib import Path

import duckdb

from pharma_dwh.ingestion.ods import SOURCE_PREFIXES, repository_root

LOGGER = logging.getLogger(__name__)
SOURCE_TABLES = tuple(SOURCE_PREFIXES)
SQL_FILENAMES = {
    "master_data": "01_transform_master_data.sql",
    "pharmacy_sales": "02_transform_pharmacy_sales.sql",
    "hospital_demand": "03_transform_hospital_demand.sql",
    "manufacturing_batch": "04_transform_manufacturing_batch.sql",
    "shipment_line": "05_transform_shipment_line.sql",
    "warehouse_inventory": "06_transform_warehouse_inventory.sql",
    "iot_reading": "07_transform_iot_reading.sql",
}
DDL_FILES = ("01_create_phase1_silver.sql", "02_create_phase2_silver.sql", "03_create_phase3_silver.sql")
SILVER_SQL_DIR = repository_root() / "sql" / "silver"
# Derived tables rebuilt from all of Silver at the end of every run
DERIVE_FILES = ("01_inventory_position.sql",)


def _duckdb_path(layer: str) -> Path:
    env_name = f"PHARMA_DUCKDB_{layer.upper()}"
    default_dir = Path(os.environ.get("PHARMA_DUCKDB_DIR", repository_root() / "warehouse"))
    default_path = default_dir / f"{layer}.duckdb"
    return Path(os.environ.get(env_name, default_path))


def _connect_silver() -> duckdb.DuckDBPyConnection:
    path = _duckdb_path("silver")
    bronze_path = _duckdb_path("bronze")
    if not bronze_path.is_file():
        raise FileNotFoundError(
            f"Bronze database does not exist: {bronze_path}; run the Bronze extract first"
        )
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
    escaped_path = str(bronze_path).replace("'", "''")
    connection.execute(
        f"ATTACH '{escaped_path}' AS bronze_source (READ_ONLY)"
    )
    escaped_silver_path = str(path).replace("'", "''")
    connection.execute(f"ATTACH '{escaped_silver_path}' AS silver_db")
    return connection


def _apply_ddl(connection: duckdb.DuckDBPyConnection) -> None:
    for name in DDL_FILES:
        ddl_path = SILVER_SQL_DIR / "ddl" / name
        if not ddl_path.is_file():
            raise FileNotFoundError(f"Silver DDL not found: {ddl_path}")
        connection.execute(ddl_path.read_text(encoding="utf-8"))


def rebuild_derived(connection: duckdb.DuckDBPyConnection) -> None:
    """Rebuild the derived Silver tables (stock positions) in one transaction."""
    connection.execute("BEGIN TRANSACTION")
    try:
        for name in DERIVE_FILES:
            connection.execute((SILVER_SQL_DIR / "derive" / name).read_text(encoding="utf-8"))
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise


def transform_all() -> dict[str, int]:
    silver_batch_id = str(uuid.uuid4())
    connection = _connect_silver()
    processed_count = 0
    valid_count = 0
    quarantined_count = 0

    try:
        _apply_ddl(connection)
        for table_name in SOURCE_TABLES:
            source_table = f"ods.{table_name}"
            sql_path = SILVER_SQL_DIR / "transform" / SQL_FILENAMES[table_name]
            if not sql_path.is_file():
                raise FileNotFoundError(f"Silver transform SQL not found: {sql_path}")
            transform_sql = sql_path.read_text(encoding="utf-8")

            batches = connection.execute(
                """
                SELECT bronze_batch.source_batch_id, bronze_batch.row_count
                FROM bronze_source.metadata.extracted_batches AS bronze_batch
                LEFT JOIN silver_db.silver.processed_bronze_batches AS processed
                  ON processed.source_table = bronze_batch.source_table
                 AND processed.source_batch_id = bronze_batch.source_batch_id
                WHERE bronze_batch.source_table = ?
                  AND processed.source_batch_id IS NULL
                ORDER BY bronze_batch.extracted_at, bronze_batch.source_batch_id
                """,
                [source_table],
            ).fetchall()

            for source_batch_id, bronze_rows in batches:
                connection.execute(
                    "SET VARIABLE source_batch_id = ?",
                    [source_batch_id],
                )
                connection.execute(
                    "SET VARIABLE silver_batch_id = ?",
                    [silver_batch_id],
                )
                connection.execute("BEGIN TRANSACTION")
                try:
                    connection.execute(transform_sql)
                    result = connection.execute(
                        """
                        SELECT rows_valid, rows_quarantined
                        FROM silver_db.silver.processed_bronze_batches
                        WHERE source_table = ? AND source_batch_id = ?
                        """,
                        [source_table, source_batch_id],
                    ).fetchone()
                    if result is None:
                        raise RuntimeError(
                            f"Silver SQL did not record batch {source_batch_id} "
                            f"from {source_table}"
                        )
                    connection.execute("COMMIT")
                except Exception:
                    connection.execute("ROLLBACK")
                    raise

                processed_count += 1
                valid_count += result[0]
                quarantined_count += result[1]
                LOGGER.info(
                    "Processed Bronze batch %s from %s: %s source rows, "
                    "%s valid, %s quarantined",
                    source_batch_id,
                    source_table,
                    bronze_rows,
                    result[0],
                    result[1],
                )

        rebuild_derived(connection)
        LOGGER.info(
            "Bronze to Silver completed: %s batches, %s valid rows, "
            "%s quarantined rows",
            processed_count,
            valid_count,
            quarantined_count,
        )
        return {
            "batches_processed": processed_count,
            "rows_valid": valid_count,
            "rows_quarantined": quarantined_count,
        }
    finally:
        connection.execute("DETACH bronze_source")
        connection.execute("DETACH silver_db")
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Incrementally validate and normalize Bronze batches into Silver."
    )
    parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    transform_all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
