"""Phase 3 Gold: TCI star schema, summary tables, query layer and DE metrics.

Runs after every successful Phase 2 Gold load (Airflow Asset schedule), because it
reuses dim_warehouse, dim_plant, fact_manufacturer_delivery and fact_sales from Phases 1 and 2.
Every task touches a DuckDB file, so all of them use the 1-slot duckdb_writer pool.
"""

from datetime import datetime, timedelta, timezone

from airflow.sdk import Asset, dag, task

from pharma_dwh.gold.traceability import load
from pharma_dwh.gold.sdi.load import SQL_DIR, publish_for_powerbi as publish
from pharma_dwh.observability import metrics

GOLD_IER = Asset("phase2_gold_ier")  # produced by phase2_gold_ier after publishing
GOLD_TCI = Asset("phase3_gold_tci")  # consumed by phase4_master


@dag(
    dag_id="phase3_gold_tci",
    description="Silver -> Gold TCI star schema, summary tables, analytical queries, DE metrics.",
    schedule=[GOLD_IER],
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1),
        "execution_timeout": timedelta(minutes=30),
        "pool": "duckdb_writer",
    },
    tags=["phase3", "gold", "tci", "query-layer"],
)
def phase3_gold_tci():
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
        return metrics.run_analytical_queries(query_dir=SQL_DIR / "gold" / "traceability" / "queries")

    @task
    def record_storage_metrics(_queries: dict) -> dict:
        return metrics.record_storage_snapshot()

    @task(outlets=[GOLD_TCI])
    def publish_for_powerbi(_storage: dict) -> dict:
        # Parquet files the TCI report reads (replaceable while Power BI is open) + the gold.duckdb copy
        return {"tci_parquet": load.export_for_powerbi(), "gold_copy": publish()}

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


phase3_gold_tci()
