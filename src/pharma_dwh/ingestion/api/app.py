"""Internal API for loading generated Phase 1 workbooks into the ODS."""

from __future__ import annotations

import hashlib
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, time as datetime_time, timezone
from pathlib import Path
from typing import BinaryIO, Iterator
from zipfile import BadZipFile

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from psycopg2 import sql
from psycopg2.extras import execute_values

from pharma_dwh.ingestion.ods import (
    PHASE1_SOURCE_PREFIXES,
    apply_schema,
    connect_ods,
    repository_root,
    source_columns,
)

LOGGER = logging.getLogger(__name__)
INSERT_PAGE_SIZE = 1000
FLAG_COLUMNS = {
    "ControlledMedicineFlag",
    "ColdChainFlag",
    "DeliveryOTIFFlag",
    "PrescriptionRequiredFlag",
    "ReturnFlag",
}
TEXT_IDENTIFIER_COLUMNS = {
    "GTIN14",
    "InternalSKU",
    "MedicineID",
    "PrimaryPlantID",
    "PrimarySupplierID",
    "SalesTransactionID",
    "PharmacyID",
    "PharmacyGLN",
    "HospitalID",
    "HospitalGLN",
    "PharmacyOrderID",
    "PharmacyDeliveryID",
    "WarehouseLotID",
    "SourceWarehouseID",
    "ProductionBatchID",
    "PrescriptionID",
    "HospitalDemandRecordID",
    "HospitalPharmacyID",
}


class WorkbookValidationError(ValueError):
    """Raised when an uploaded workbook does not match the ODS contract."""


def _sql_dir() -> Path:
    return Path(os.environ.get("PHARMA_SQL_DIR", repository_root() / "sql"))


def _safe_filename(filename: str | None) -> str:
    normalized = (filename or "").replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    if not normalized or normalized in {".", ".."}:
        raise WorkbookValidationError("Upload must have a filename")
    if Path(normalized).suffix.lower() != ".xlsx":
        raise WorkbookValidationError("Only .xlsx files are accepted")
    return normalized


def _source_table(source: str, filename: str) -> str:
    prefix = PHASE1_SOURCE_PREFIXES.get(source)
    if prefix is None:
        raise WorkbookValidationError(f"Unsupported source: {source}")
    if not filename.startswith(prefix):
        raise WorkbookValidationError(
            f"{filename} must start with {prefix!r} for source {source!r}"
        )
    return source


def _file_sha256(file: BinaryIO) -> str:
    digest = hashlib.sha256()
    file.seek(0)
    for chunk in iter(lambda: file.read(1024 * 1024), b""):
        digest.update(chunk)
    file.seek(0)
    return digest.hexdigest()


def _cell_to_text(value, column: str, row_number: int) -> str | None:
    if value is None:
        return None
    if column in TEXT_IDENTIFIER_COLUMNS and not isinstance(value, str):
        raise WorkbookValidationError(
            f"Excel row {row_number}: {column} must be stored as text "
            "to preserve leading zeros and identifier precision"
        )
    if isinstance(value, datetime):
        if value.time() == datetime_time.min:
            return value.date().isoformat()
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        if column in FLAG_COLUMNS:
            return "Y" if value else "N"
        return str(value)
    return str(value)


def _workbook_rows(
    file: BinaryIO, expected_columns: list[str]
) -> Iterator[tuple[int, tuple[str | None, ...]]]:
    file.seek(0)
    try:
        workbook = load_workbook(file, read_only=True, data_only=True, keep_links=False)
    except (BadZipFile, InvalidFileException, KeyError, OSError) as error:
        raise WorkbookValidationError("Upload is not a valid .xlsx workbook") from error

    try:
        if not workbook.worksheets:
            raise WorkbookValidationError("Workbook contains no worksheets")
        worksheet = workbook.worksheets[0]
        header = next(
            worksheet.iter_rows(min_row=1, max_row=1, values_only=True),
            None,
        )
        header_values = list(header or ())
        while header_values and header_values[-1] is None:
            header_values.pop()
        if header_values != expected_columns:
            raise WorkbookValidationError(
                f"Worksheet header does not match the {len(expected_columns)} "
                "expected source columns"
            )

        for row_number, raw_row in enumerate(
            worksheet.iter_rows(min_row=2, values_only=True),
            start=2,
        ):
            values = list(raw_row)
            if any(value is not None for value in values[len(expected_columns) :]):
                raise WorkbookValidationError(
                    f"Excel row {row_number} has values beyond the source columns"
                )
            values = values[: len(expected_columns)]
            if not any(value is not None for value in values):
                continue
            yield (
                row_number - 1,
                tuple(
                    _cell_to_text(value, column, row_number)
                    for column, value in zip(expected_columns, values)
                ),
            )
    finally:
        workbook.close()


def _mark_failed(connection, batch_id: uuid.UUID, duration_ms: int, error: str) -> None:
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
            (duration_ms, error[:4000], batch_id),
        )
    connection.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    connection = connect_ods("phase1_ingestion_api")
    try:
        apply_schema(connection, _sql_dir())
    finally:
        connection.close()
    yield


app = FastAPI(
    title="Pharma DWH ODS Ingestion API",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, str]:
    connection = connect_ods("phase1_ingestion_api_health")
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return {"status": "ok"}
    finally:
        connection.close()


@app.post("/ingest")
def ingest_workbook(
    source: str = Form(...),
    file: UploadFile = File(...),
) -> dict[str, object]:
    try:
        filename = _safe_filename(file.filename)
        table_name = _source_table(source, filename)
    except WorkbookValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    file_hash = _file_sha256(file.file)
    connection = connect_ods("phase1_xlsx_ingestion")
    started = time.perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT batch_id, rows_loaded
                FROM observability.batch_load_log
                WHERE source_table = %s
                  AND source_sha256 = %s
                  AND status = 'succeeded'
                """,
                (f"ods.{table_name}", file_hash),
            )
            previous = cursor.fetchone()
        connection.commit()
        if previous:
            return {
                "status": "skipped",
                "source_table": f"ods.{table_name}",
                "source_file": filename,
                "batch_id": str(previous[0]),
                "rows_loaded": previous[1],
            }

        batch_id = uuid.uuid4()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO observability.batch_load_log (
                    batch_id, source_table, source_file, source_sha256,
                    started_at, status
                )
                VALUES (%s, %s, %s, %s, clock_timestamp(), 'running')
                """,
                (batch_id, f"ods.{table_name}", filename, file_hash),
            )
        connection.commit()

        try:
            with connection.cursor() as cursor:
                columns = source_columns(cursor, table_name)
                insert_columns = [
                    *(sql.Identifier(column) for column in columns),
                    sql.Identifier("_batch_id"),
                    sql.Identifier("_source_file"),
                    sql.Identifier("_ingested_at"),
                    sql.Identifier("_source_row_number"),
                ]
                insert_statement = sql.SQL(
                    "INSERT INTO {}.{} ({}) VALUES %s"
                ).format(
                    sql.Identifier("ods"),
                    sql.Identifier(table_name),
                    sql.SQL(", ").join(insert_columns),
                )

                rows_loaded = 0
                rows_read = 0
                batch_rows: list[tuple[object, ...]] = []
                ingested_at = datetime.now(timezone.utc)
                for source_row_number, values in _workbook_rows(
                    file.file, columns
                ):
                    rows_read += 1
                    batch_rows.append(
                        (
                            *values,
                            batch_id,
                            filename,
                            ingested_at,
                            source_row_number,
                        )
                    )
                    if len(batch_rows) == INSERT_PAGE_SIZE:
                        execute_values(
                            cursor,
                            insert_statement.as_string(connection),
                            batch_rows,
                            page_size=INSERT_PAGE_SIZE,
                        )
                        rows_loaded += len(batch_rows)
                        batch_rows.clear()

                if batch_rows:
                    execute_values(
                        cursor,
                        insert_statement.as_string(connection),
                        batch_rows,
                        page_size=INSERT_PAGE_SIZE,
                    )
                    rows_loaded += len(batch_rows)

                if rows_read == 0:
                    raise WorkbookValidationError(
                        "Workbook contains no non-empty data rows"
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
        except WorkbookValidationError as error:
            connection.rollback()
            _mark_failed(
                connection,
                batch_id,
                int((time.perf_counter() - started) * 1000),
                str(error),
            )
            raise HTTPException(status_code=422, detail=str(error)) from error
        except Exception as error:
            connection.rollback()
            _mark_failed(
                connection,
                batch_id,
                int((time.perf_counter() - started) * 1000),
                str(error),
            )
            LOGGER.exception("ODS ingestion failed for batch %s", batch_id)
            raise HTTPException(
                status_code=500,
                detail=f"ODS ingestion failed; batch {batch_id} is marked failed",
            ) from error

        LOGGER.info(
            "Loaded %s rows into ods.%s from %s (batch %s, %s ms)",
            rows_loaded,
            table_name,
            filename,
            batch_id,
            duration_ms,
        )
        return {
            "status": "succeeded",
            "source_table": f"ods.{table_name}",
            "source_file": filename,
            "batch_id": str(batch_id),
            "rows_loaded": rows_loaded,
        }
    finally:
        connection.close()
