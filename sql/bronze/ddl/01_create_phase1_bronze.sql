CREATE SCHEMA IF NOT EXISTS bronze_db.bronze;
CREATE SCHEMA IF NOT EXISTS bronze_db.metadata;

CREATE TABLE IF NOT EXISTS bronze_db.bronze.master_data AS
SELECT
    source_row.* EXCLUDE (
        "_ods_row_id", "_batch_id", "_source_file", "_ingested_at",
        "_source_row_number"
    ),
    CAST(NULL AS BIGINT) AS "_source_ods_row_id",
    CAST(NULL AS VARCHAR) AS "_source_batch_id",
    CAST(NULL AS VARCHAR) AS "_source_file",
    CAST(NULL AS TIMESTAMPTZ) AS "_source_ingested_at",
    CAST(NULL AS BIGINT) AS "_source_row_number",
    CAST(NULL AS VARCHAR) AS "_extract_batch_id",
    CAST(NULL AS TIMESTAMPTZ) AS "_extracted_at",
    CAST(NULL AS VARCHAR) AS "_source_table"
FROM source_pg.ods.master_data AS source_row
WHERE FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS bronze_master_data_source_row_uidx
    ON bronze_db.bronze.master_data ("_source_ods_row_id");

CREATE TABLE IF NOT EXISTS bronze_db.bronze.pharmacy_sales AS
SELECT
    source_row.* EXCLUDE (
        "_ods_row_id", "_batch_id", "_source_file", "_ingested_at",
        "_source_row_number"
    ),
    CAST(NULL AS BIGINT) AS "_source_ods_row_id",
    CAST(NULL AS VARCHAR) AS "_source_batch_id",
    CAST(NULL AS VARCHAR) AS "_source_file",
    CAST(NULL AS TIMESTAMPTZ) AS "_source_ingested_at",
    CAST(NULL AS BIGINT) AS "_source_row_number",
    CAST(NULL AS VARCHAR) AS "_extract_batch_id",
    CAST(NULL AS TIMESTAMPTZ) AS "_extracted_at",
    CAST(NULL AS VARCHAR) AS "_source_table"
FROM source_pg.ods.pharmacy_sales AS source_row
WHERE FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS bronze_pharmacy_sales_source_row_uidx
    ON bronze_db.bronze.pharmacy_sales ("_source_ods_row_id");

CREATE TABLE IF NOT EXISTS bronze_db.bronze.hospital_demand AS
SELECT
    source_row.* EXCLUDE (
        "_ods_row_id", "_batch_id", "_source_file", "_ingested_at",
        "_source_row_number"
    ),
    CAST(NULL AS BIGINT) AS "_source_ods_row_id",
    CAST(NULL AS VARCHAR) AS "_source_batch_id",
    CAST(NULL AS VARCHAR) AS "_source_file",
    CAST(NULL AS TIMESTAMPTZ) AS "_source_ingested_at",
    CAST(NULL AS BIGINT) AS "_source_row_number",
    CAST(NULL AS VARCHAR) AS "_extract_batch_id",
    CAST(NULL AS TIMESTAMPTZ) AS "_extracted_at",
    CAST(NULL AS VARCHAR) AS "_source_table"
FROM source_pg.ods.hospital_demand AS source_row
WHERE FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS bronze_hospital_demand_source_row_uidx
    ON bronze_db.bronze.hospital_demand ("_source_ods_row_id");

CREATE TABLE IF NOT EXISTS bronze_db.metadata.extracted_batches (
    source_table VARCHAR NOT NULL,
    source_batch_id VARCHAR NOT NULL,
    extract_batch_id VARCHAR NOT NULL,
    row_count BIGINT NOT NULL,
    extracted_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (source_table, source_batch_id)
);

CREATE TABLE IF NOT EXISTS bronze_db.metadata.extract_runs (
    extract_batch_id VARCHAR PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    batches_extracted BIGINT NOT NULL DEFAULT 0,
    rows_extracted BIGINT NOT NULL DEFAULT 0,
    status VARCHAR NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    error_message VARCHAR
);
