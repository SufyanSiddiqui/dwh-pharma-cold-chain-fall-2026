CREATE TABLE IF NOT EXISTS observability.ods_extract_log (
    source_table TEXT NOT NULL,
    source_batch_id UUID NOT NULL,
    extract_batch_id UUID NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    rows_extracted BIGINT NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    error_message TEXT,
    PRIMARY KEY (source_table, source_batch_id)
);
