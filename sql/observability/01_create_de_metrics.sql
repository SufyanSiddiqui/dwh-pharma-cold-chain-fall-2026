-- Data-engineering metrics that Grafana reads (Postgres database pharma_dwh).
-- observability.batch_load_log (batch ingestion) is created with the ODS tables.

CREATE SCHEMA IF NOT EXISTS observability;

-- One row per analytical query execution (Query dashboard)
CREATE TABLE IF NOT EXISTS observability.query_log (
    query_log_id  BIGSERIAL PRIMARY KEY,
    run_id        TEXT NOT NULL,          -- one id per query-runner execution
    query_name    TEXT NOT NULL,          -- e.g. q2_channel_revenue_margin
    query_variant TEXT NOT NULL,          -- 'base' (star schema) or 'summary' (pre-aggregated table)
    executed_at   TIMESTAMPTZ NOT NULL,
    duration_ms   NUMERIC(12,3) NOT NULL,
    row_count     INTEGER,
    status        TEXT NOT NULL CHECK (status IN ('succeeded', 'failed')),
    error_message TEXT,
    triggered_by  TEXT NOT NULL           -- e.g. airflow
);

-- One row per table per snapshot (Storage dashboard)
CREATE TABLE IF NOT EXISTS observability.storage_snapshot (
    snapshot_id     TEXT NOT NULL,
    snapshot_at     TIMESTAMPTZ NOT NULL,
    layer           TEXT NOT NULL,        -- ods, bronze, silver, gold
    table_name      TEXT NOT NULL,        -- '(database file)' = whole file / database size
    source_domain   TEXT NOT NULL,        -- 01 Master data, 05 Pharmacy sales, 06 Hospital demand, ...
    row_count       BIGINT,
    size_mb         NUMERIC(14,3),
    min_date        DATE,
    max_date        DATE,
    distinct_months INTEGER,
    PRIMARY KEY (snapshot_id, layer, table_name)
);
