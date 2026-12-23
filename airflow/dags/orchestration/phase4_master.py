"""Phase 4 master DAG: the IIC fact constellation, built after the three marts.

Chain (Airflow Assets): generator batch -> Bronze/Silver -> phase1_gold_sdi -> phase2_gold_ier
-> phase3_gold_tci -> this DAG. It starts only after Phase 3 Gold publishes, so the Phase 1, 2 and 3
facts it reads are complete. Every task touches a DuckDB file, so all of them use the 1-slot
duckdb_writer pool. Reliability: 2 retries, a 20-minute timeout per task and a 45-minute Deadline Alert.
"""

from datetime import datetime, timedelta, timezone

from airflow.sdk import Asset, dag, task
from airflow.sdk.definitions.deadline import AsyncCallback, DeadlineAlert, DeadlineReference

from pharma_dwh.gold.constellation import load
from pharma_dwh.gold.sdi.load import SQL_DIR, publish_for_powerbi as publish
from pharma_dwh.observability import metrics

GOLD_TCI = Asset("phase3_gold_tci")  # produced by phase3_gold_tci after publishing
GOLD_IIC = Asset("phase4_gold_iic")
DEADLINE_MINUTES = 45


@dag(
    dag_id="phase4_master",
    description="Gold Phase 1-3 -> IIC fact constellation, checks, queries, DE metrics, Power BI export.",
    schedule=[GOLD_TCI],
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    deadline=DeadlineAlert(
        reference=DeadlineReference.DAGRUN_QUEUED_AT,
        interval=timedelta(minutes=DEADLINE_MINUTES),
        callback=AsyncCallback("pharma_dwh.observability.alerts.log_deadline_miss",
                               kwargs={"minutes": DEADLINE_MINUTES}),
    ),
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
        "execution_timeout": timedelta(minutes=20),
        "pool": "duckdb_writer",
    },
    tags=["phase4", "gold", "iic", "constellation", "master"],
)
def phase4_master():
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
    def refresh_powerbi_views(_checks: dict) -> dict:
        return load.refresh_powerbi_views()

    @task
    def run_analytical_queries(_views: dict) -> dict:
        return metrics.run_analytical_queries(query_dir=SQL_DIR / "gold" / "constellation" / "queries")

    @task
    def record_storage_metrics(_queries: dict) -> dict:
        return metrics.record_storage_snapshot()

    @task(outlets=[GOLD_IIC])
    def publish_for_powerbi(_storage: dict) -> dict:
        # Parquet files the IIC report reads + the gold.duckdb copy
        return {"iic_parquet": load.export_for_powerbi(), "gold_copy": publish()}

    publish_for_powerbi(record_storage_metrics(
        run_analytical_queries(
            refresh_powerbi_views(
                validate_gold(
                    load_facts(
                        build_dimensions()
                    )
                )
            )
        )
    ))


phase4_master()
