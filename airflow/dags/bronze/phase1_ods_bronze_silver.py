"""Incremental ODS -> Bronze -> Silver pipeline (Phase 1 sales/demand and Phase 2 inventory tables)."""

from datetime import datetime, timedelta, timezone

from airflow.sdk import Asset, dag, task

from pharma_dwh.bronze.extract import extract_all
from pharma_dwh.silver.transform import transform_all

SILVER_SDI = Asset("phase1_silver_sdi")  # triggers the phase1_gold_sdi DAG


@dag(
    dag_id="phase1_ods_bronze_silver",
    description="Extract successful ODS batches (Phase 1 and 2) into Bronze and normalize to Silver.",
    schedule="*/5 * * * *",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1),
        "execution_timeout": timedelta(minutes=30),
    },
    tags=["phase1", "phase2", "bronze", "silver"],
)
def phase1_ods_bronze_silver():
    @task(pool="duckdb_writer")
    def extract_ods_to_bronze() -> dict[str, int]:
        return extract_all()

    @task(pool="duckdb_writer", outlets=[SILVER_SDI])
    def validate_normalize_to_silver(_extract_result: dict[str, int]) -> dict[str, int]:
        return transform_all()

    validate_normalize_to_silver(extract_ods_to_bronze())


phase1_ods_bronze_silver()
