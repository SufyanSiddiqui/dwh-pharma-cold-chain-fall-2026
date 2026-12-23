"""Load the historical CSV seed files (Phase 1: 01/05/06, Phase 2: 02/03/04) into the Postgres ODS.

Files that were already loaded (same SHA-256) are skipped, so running it again only adds new files.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import time
import uuid
from pathlib import Path

from psycopg2 import sql

from pharma_dwh.ingestion.ods import (
    apply_schema,
    connect_ods,
    repository_root,
    source_columns,
)

LOGGER = logging.getLogger(__name__)

SOURCE_FILES = (
    ("01_master_data.csv", "master_data"),
    ("05_pharmacy_sales_data.csv", "pharmacy_sales"),
    ("06_hospital_demand_data.csv", "hospital_demand"),
    ("02_manufacturing_data.csv", "manufacturing_batch"),
    ("03_manufacturer_delivery_data.csv", "shipment_line"),
    ("04_warehouse_data.csv", "warehouse_inventory"),
    ("07_iot_streaming_data.csv", "iot_reading"),
)
def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_header(path: Path, expected_columns: list[str]) -> None:
    import csv

    with path.open(encoding="utf-8-sig", newline="") as source:
        actual_columns = next(csv.reader(source), None)
    if actual_columns != expected_columns:
        raise ValueError(
            f"CSV header mismatch for {path.name}: expected "
            f"{expected_columns!r}, got {actual_columns!r}"
        )


def _load_file(connection, path: Path, table_name: str) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Seed CSV not found: {path}")

    digest = _sha256(path)
    source_table = f"ods.{table_name}"
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT batch_id
            FROM observability.batch_load_log
            WHERE source_table = %s
              AND source_sha256 = %s
              AND status = 'succeeded'
            """,
            (source_table, digest),
        )
        prior_batch = cursor.fetchone()
    connection.commit()
    if prior_batch:
        LOGGER.info(
            "Skipping %s: identical file already loaded as batch %s",
            path.name,
            prior_batch[0],
        )
        return "skipped"

    batch_id = uuid.uuid4()
    started = time.perf_counter()
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO observability.batch_load_log (
                batch_id, source_table, source_file, source_sha256,
                started_at, status
            )
            VALUES (%s, %s, %s, %s, clock_timestamp(), 'running')
            """,
            (batch_id, source_table, path.name, digest),
        )
    connection.commit()

    try:
        with connection.cursor() as cursor:
            columns = source_columns(cursor, table_name)
            _validate_header(path, columns)

            stage = sql.Identifier("phase1_seed_stage")
            stage_columns = [
                sql.SQL('"_source_row_number" BIGINT GENERATED ALWAYS AS IDENTITY')
            ]
            stage_columns.extend(
                sql.SQL("{} TEXT").format(sql.Identifier(column))
                for column in columns
            )
            cursor.execute(
                sql.SQL("CREATE TEMP TABLE {} ({}) ON COMMIT DROP").format(
                    stage, sql.SQL(", ").join(stage_columns)
                )
            )

            copy_statement = sql.SQL(
                "COPY {} ({}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
            ).format(
                stage,
                sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            )
            with path.open(encoding="utf-8-sig", newline="") as source:
                cursor.copy_expert(copy_statement.as_string(connection), source)

            cursor.execute(
                sql.SQL("SELECT count(*) FROM {}").format(stage)
            )
            rows_read = cursor.fetchone()[0]
            if rows_read == 0:
                raise RuntimeError(f"{path.name} has no data rows")

            target_columns = [
                *(sql.Identifier(column) for column in columns),
                sql.Identifier("_batch_id"),
                sql.Identifier("_source_file"),
                sql.Identifier("_ingested_at"),
                sql.Identifier("_source_row_number"),
            ]
            source_select = [
                *(sql.Identifier(column) for column in columns),
                sql.Placeholder(),
                sql.Placeholder(),
                sql.SQL("clock_timestamp()"),
                sql.Identifier("_source_row_number"),
            ]
            cursor.execute(
                sql.SQL(
                    "INSERT INTO {}.{} ({}) "
                    "SELECT {} FROM {} ORDER BY {}"
                ).format(
                    sql.Identifier("ods"),
                    sql.Identifier(table_name),
                    sql.SQL(", ").join(target_columns),
                    sql.SQL(", ").join(source_select),
                    stage,
                    sql.Identifier("_source_row_number"),
                ),
                (batch_id, path.name),
            )
            rows_loaded = cursor.rowcount
            if rows_loaded != rows_read:
                raise RuntimeError(
                    f"Row-count mismatch for {path.name}: "
                    f"COPY read {rows_read}, inserted {rows_loaded}"
                )

            duration_ms = int((time.perf_counter() - started) * 1000)
            cursor.execute(
                """
                UPDATE observability.batch_load_log
                SET finished_at = clock_timestamp(),
                    duration_ms = %s,
                    status = 'succeeded',
                    rows_read = %s,
                    rows_loaded = %s
                WHERE batch_id = %s
                """,
                (duration_ms, rows_read, rows_loaded, batch_id),
            )
        connection.commit()
    except Exception as error:
        connection.rollback()
        duration_ms = int((time.perf_counter() - started) * 1000)
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE observability.batch_load_log
                SET finished_at = clock_timestamp(),
                    duration_ms = %s,
                    status = 'failed',
                    error_message = %s
                WHERE batch_id = %s
                """,
                (duration_ms, str(error)[:4000], batch_id),
            )
        connection.commit()
        raise

    LOGGER.info(
        "Loaded %s rows into %s from %s (batch %s, %s ms)",
        rows_loaded,
        source_table,
        path.name,
        batch_id,
        duration_ms,
    )
    return "succeeded"


def run_seed(data_dir: Path | None = None, sql_dir: Path | None = None) -> dict[str, str]:
    """Create the ODS tables and load every seed CSV not loaded yet.

    Returns {file name: "succeeded" | "skipped"}. Fails before loading anything if a file is missing,
    so a forgotten Phase 2 file is noticed instead of silently left out.
    """
    data_dir = data_dir or Path(os.environ.get("PHARMA_DATA_DIR", repository_root() / "data"))
    sql_dir = sql_dir or Path(os.environ.get("PHARMA_SQL_DIR", repository_root() / "sql"))
    source_dir = data_dir / "source"
    missing = [name for name, _ in SOURCE_FILES if not (source_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing seed CSV files in {source_dir}: {', '.join(missing)}")

    connection = connect_ods("phase1_ods_seed")
    try:
        apply_schema(connection, sql_dir)
        result = {filename: _load_file(connection, source_dir / filename, table_name)
                  for filename, table_name in SOURCE_FILES}
    finally:
        connection.close()
    loaded = [name for name, status in result.items() if status == "succeeded"]
    LOGGER.info("ODS seed: loaded %s, skipped %s (already loaded)",
                ", ".join(loaded) or "nothing new", len(result) - len(loaded))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create the ODS tables and load the historical seed CSVs."
    )
    parser.add_argument("--data-dir", type=Path, default=None,
                        help="Root data directory containing source/ (default: PHARMA_DATA_DIR)")
    parser.add_argument("--sql-dir", type=Path, default=None,
                        help="Root SQL directory (default: PHARMA_SQL_DIR)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run_seed(args.data_dir, args.sql_dir)
    except FileNotFoundError as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
