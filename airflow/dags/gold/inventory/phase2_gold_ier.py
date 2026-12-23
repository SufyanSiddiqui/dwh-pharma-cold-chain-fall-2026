"""Phase 2 Gold: IER star schema, summary tables, query layer and DE metrics.

Runs after every successful Phase 1 Gold load (Airflow Asset schedule), because it
reuses the shared dim_date, dim_location and dim_medicine that Phase 1 builds.
Every task touches a DuckDB file, so all of them use the 1-slot duckdb_writer pool.
"""

from datetime import datetime, timedelta, timezone

from airflow.sdk import Asset, dag, task

from pharma_dwh.gold.inventory import load
from pharma_dwh.gold.sdi.load import SQL_DIR, publish_for_powerbi as publish
from pharma_dwh.observability import metrics

GOLD_SDI = Asset("phase1_gold_sdi")  # produced by phase1_gold_sdi after validation
GOLD_IER = Asset("phase2_gold_ier")  # consumed by phase3_gold_tci


@dag(
    dag_id="phase2_gold_ier",
    description="Silver -> Gold IER star schema, summary tables, analytical queries, DE metrics.",
    schedule=[GOLD_SDI],
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1),
        "execution_timeout": timedelta(minutes=30),
        "pool": "duckdb_writer",
    },
    tags=["phase2", "gold", "ier", "query-layer"],
)
def phase2_gold_ier():
    @task
    def build_dimensions() -> dict:
        return load.build_dimensions()

    @task
    def load_facts(_dimensions: dict) -> dict:
        return load.load_facts()

    @task
    def validate_gold(_facts: dict) -> dict:
        return load.validate()

    @task
    def refresh_summary_tables(_checks: dict) -> dict:
        return load.refresh_summary_tables()

    @task
    def run_analytical_queries(_summaries: dict) -> dict:
        return metrics.run_analytical_queries(query_dir=SQL_DIR / "gold" / "inventory" / "queries")

    @task
    def record_storage_metrics(_queries: dict) -> dict:
        return metrics.record_storage_snapshot()

    @task(outlets=[GOLD_IER])
    def publish_for_powerbi(_storage: dict) -> dict:
        # Parquet files the IER report reads (replaceable while Power BI is open) + the gold.duckdb copy
        return {"ier_parquet": load.export_for_powerbi(), "gold_copy": publish()}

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


phase2_gold_ier()
