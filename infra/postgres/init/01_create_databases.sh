#!/bin/bash
# Runs ONCE, the first time the Postgres container starts with an empty data volume.
# To re-run it: docker compose down -v  (⚠️ deletes all database data), then docker compose up -d
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE DATABASE airflow;
    CREATE DATABASE pharma_dwh;
EOSQL

# Postgres is the SOURCE side of the platform:
#   ods           = Operational Data Store / staging: raw ingested files + stream events (append-only)
#   observability = metrics for the Data Engineering dashboards (batch, stream, storage, query)
# The Medallion layers (Bronze, Silver, Gold) live in DuckDB files under warehouse/, not in Postgres.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname pharma_dwh <<-EOSQL
    CREATE SCHEMA IF NOT EXISTS ods;
    CREATE SCHEMA IF NOT EXISTS observability;
EOSQL

echo "pharma_dwh init: databases [airflow, pharma_dwh] and schemas [ods, observability] created."
