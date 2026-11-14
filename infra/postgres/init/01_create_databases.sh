#!/bin/bash
# Runs ONCE, the first time the Postgres container starts with an empty data volume.
# To re-run it: docker compose down -v  (⚠️ deletes all database data), then docker compose up -d
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE DATABASE airflow;
    CREATE DATABASE pharma_dwh;
EOSQL

# Medallion schemas: Bronze (raw / ODS), Silver (cleaned, conformed), observability (DE metrics).
# Gold lives in DuckDB (warehouse/pharma_dwh.duckdb), not in Postgres.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname pharma_dwh <<-EOSQL
    CREATE SCHEMA IF NOT EXISTS bronze;
    CREATE SCHEMA IF NOT EXISTS silver;
    CREATE SCHEMA IF NOT EXISTS observability;
EOSQL

echo "pharma_dwh init: databases [airflow, pharma_dwh] and schemas [bronze, silver, observability] created."
