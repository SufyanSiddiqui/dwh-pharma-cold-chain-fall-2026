"""Deadline Alert callback (Airflow 3 replaced sla= with Deadline Alerts).

Airflow runs it in the triggerer when a DAG run misses its deadline, so it must be an async,
top-level function. It writes a warning to the triggerer log; the run itself keeps going.
"""

import logging

LOGGER = logging.getLogger(__name__)


async def log_deadline_miss(**kwargs) -> None:
    context = kwargs.get("context") or {}
    dag_run = context.get("dag_run")
    LOGGER.warning("Deadline missed: %s run %s did not finish within %s minutes",
                   getattr(dag_run, "dag_id", kwargs.get("dag_id")), getattr(dag_run, "run_id", "?"),
                   kwargs.get("minutes"))
