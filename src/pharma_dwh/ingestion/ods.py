"""Shared Postgres ODS connection and schema helpers."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg2
from psycopg2.extras import register_uuid

PHASE1_SOURCE_PREFIXES = {
    "master_data": "01_master_data_",
    "pharmacy_sales": "05_pharmacy_sales_data_",
    "hospital_demand": "06_hospital_demand_data_",
}
PHASE2_SOURCE_PREFIXES = {
    "manufacturing_batch": "02_manufacturing_data_",
    "shipment_line": "03_manufacturer_delivery_data_",
    "warehouse_inventory": "04_warehouse_data_",
}
PHASE3_SOURCE_PREFIXES = {
    "iot_reading": "07_iot_streaming_data_",
}
# every ODS table, in load order (parents first: medicine -> batches -> shipments -> warehouse lots -> readings)
SOURCE_PREFIXES = {**PHASE1_SOURCE_PREFIXES, **PHASE2_SOURCE_PREFIXES, **PHASE3_SOURCE_PREFIXES}
ODS_DDL_FILES = ("01_create_phase1_ods.sql", "03_create_phase2_ods.sql", "04_create_phase3_ods.sql")
METADATA_COLUMNS = {
    "_ods_row_id",
    "_batch_id",
    "_source_file",
    "_ingested_at",
    "_source_row_number",
}


def repository_root() -> Path:
    return Path(__file__).resolve().parents[3]


def connect_ods(application_name: str) -> psycopg2.extensions.connection:
    dsn = os.environ.get("AIRFLOW_CONN_PHARMA_DWH_PG")
    if not dsn:
        raise RuntimeError("AIRFLOW_CONN_PHARMA_DWH_PG must be set")
    connection = psycopg2.connect(dsn, application_name=application_name)
    register_uuid(conn_or_curs=connection)
    return connection


def apply_schema(connection, sql_dir: Path) -> None:
    for name in ODS_DDL_FILES:
        ddl_path = sql_dir / "ods" / "ddl" / name
        if not ddl_path.is_file():
            raise FileNotFoundError(f"ODS DDL file not found: {ddl_path}")
        with connection.cursor() as cursor:
            cursor.execute(ddl_path.read_text(encoding="utf-8"))
    connection.commit()


def source_columns(cursor, table_name: str) -> list[str]:
    cursor.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'ods' AND table_name = %s
        ORDER BY ordinal_position
        """,
        (table_name,),
    )
    columns = [
        row[0] for row in cursor.fetchall() if row[0] not in METADATA_COLUMNS
    ]
    if not columns:
        raise RuntimeError(f"ODS table ods.{table_name} has no source columns")
    return columns
