"""Load the historical seed CSVs (data/source/01-06) into the Postgres ODS.

Trigger it by hand whenever a phase adds new source files. Files already loaded (same content)
are skipped, so it is safe to run any time. phase1_ods_bronze_silver (every 5 minutes)
picks up the new ODS batches on its own.
"""
from datetime import timedelta

from airflow.sdk import DAG, task

with DAG(
    dag_id="seed_ods",
    description="Load any seed CSV in data/source that the ODS does not have yet.",
    schedule=None,
    catchup=False,
    tags=["ingestion", "seed"],
):

    @task(execution_timeout=timedelta(minutes=30))
    def load_seed_files() -> dict:
        from pharma_dwh.ingestion.seed import run_seed

        result = run_seed()  # {file: "succeeded" | "skipped"}, shown as this task's return value
        loaded = [name for name, status in result.items() if status == "succeeded"]
        print("ODS updated with: " + ", ".join(loaded) if loaded else "ODS already up to date: nothing new to load")
        print("phase1_ods_bronze_silver loads the new batches into Bronze and Silver within 5 minutes.")
        return result

    load_seed_files()
