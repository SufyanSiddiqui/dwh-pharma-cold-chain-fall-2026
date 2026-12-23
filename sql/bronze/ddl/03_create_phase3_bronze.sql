-- Phase 3 Bronze table: same shape as the ODS table plus lineage columns (see 01_create_phase1_bronze.sql).

CREATE TABLE IF NOT EXISTS bronze_db.bronze.iot_reading AS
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
FROM source_pg.ods.iot_reading AS source_row
WHERE FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS bronze_iot_reading_source_row_uidx
    ON bronze_db.bronze.iot_reading ("_source_ods_row_id");
