# Superset image with drivers for DuckDB (Gold) and Postgres (Silver / observability).
FROM apache/superset:4.1.1

USER root
RUN pip install --no-cache-dir duckdb==1.1.3 duckdb-engine==0.13.6 psycopg2-binary==2.9.10
# Fail the build loudly if the drivers went into a different Python than the one Superset runs on.
RUN python -c "import duckdb, duckdb_engine, psycopg2; print('superset drivers OK')"
USER superset
