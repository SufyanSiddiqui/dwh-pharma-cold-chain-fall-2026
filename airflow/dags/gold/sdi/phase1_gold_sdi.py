"""Phase 1 Gold: SDI star schema, summary tables, query layer and DE metrics.

Runs automatically after every successful Silver load (Airflow Asset schedule).
Every task touches a DuckDB file, so all of them use the 1-slot duckdb_writer pool.
"""

from datetime import datetime, timedelta, timezone

from airflow.sdk import Asset, dag, task

from pharma_dwh.gold.sdi import load
from pharma_dwh.observability import metrics

SILVER_SDI = Asset("phase1_silver_sdi")  # produced by phase1_ods_bronze_silver
GOLD_SDI = Asset("phase1_gold_sdi")      # triggers phase2_gold_ier once Phase 1 Gold is valid


@dag(
    dag_id="phase1_gold_sdi",
    description="Silver -> Gold SDI star schema, summary tables, analytical queries, DE metrics.",
    schedule=[SILVER_SDI],
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1),
        "execution_timeout": timedelta(minutes=30),
        "pool": "duckdb_writer",
    },
    tags=["phase1", "gold", "sdi", "query-layer"],
)
def phase1_gold_sdi():
    @task
    def build_dimensions() -> dict:
        return load.build_dimensions()

    @task
    def load_facts(_dimensions: dict) -> dict:
        return load.load_facts()

    @task(outlets=[GOLD_SDI])
    def validate_gold(_facts: dict) -> dict:
        return load.validate()

    @task
    def refresh_summary_tables(_checks: dict) -> dict:
        return load.refresh_summary_tables()

    @task
    def run_analytical_queries(_summaries: dict) -> dict:
        return metrics.run_analytical_queries()

    @task
    def record_storage_metrics(_queries: dict) -> dict:
        return metrics.record_storage_snapshot()

    @task
    def publish_for_powerbi(_storage: dict) -> dict:
        # Parquet files the SDI report reads (replaceable while Power BI is open) + the gold.duckdb copy
        return {"sdi_parquet": load.export_for_powerbi(), "gold_copy": load.publish_for_powerbi()}

    publish_for_powerbi(record_storage_metrics(
        run_analytical_queries(
            refresh_summary_tables(
                validate_gold(
                    load_facts(
                        build_dimensions()
                    )
                )
            )
        )
    ))


phase1_gold_sdi()
