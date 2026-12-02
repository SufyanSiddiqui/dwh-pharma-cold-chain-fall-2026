"""Generate one month of new source data into data/landing/batch/.

Trigger it with the `period` parameter (for example 2026-01). Each period is generated once;
running the same period again fails on purpose.

The task normally takes a few seconds. If it runs for 10 minutes something is stuck
(usually the laptop is out of memory), so Airflow fails it instead of hanging forever.
"""
from datetime import timedelta

from airflow.sdk import DAG, Param, task

with DAG(
    dag_id="generate_batch",
    schedule=None,
    catchup=False,
    params={"period": Param("2026-01", type="string", pattern=r"^\d{4}-\d{2}$")},
    tags=["generation"],
):

    @task(execution_timeout=timedelta(minutes=10))
    def generate(params=None):
        from pharma_dwh.generator.generate import generate as run

        run(params["period"])

    generate()
