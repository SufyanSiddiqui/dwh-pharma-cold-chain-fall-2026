# Superset image with drivers for DuckDB (Gold layer) and Postgres (ODS / observability).
FROM apache/superset:6.1.0

USER root
# Superset 6 runs from a uv virtualenv at /app/.venv that has no pip of its own:
# a plain `pip install` would land in the system Python and Superset would not see the drivers.
# The published (lean) image also ships no Postgres driver, so psycopg2 is added here.
# DuckDB: keep IDENTICAL to infra/airflow/requirements.txt (same file format on both sides).
RUN uv pip install --python /app/.venv/bin/python --no-cache \
      duckdb==1.5.6 duckdb-engine==0.17.0 psycopg2-binary==2.9.13
# Fail the build loudly if the drivers are not importable by Superset's own Python.
RUN /app/.venv/bin/python -c "import duckdb, duckdb_engine, psycopg2; print('superset drivers OK, duckdb', duckdb.__version__)"
USER superset
