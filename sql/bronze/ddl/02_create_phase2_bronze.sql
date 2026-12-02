-- Phase 2 Bronze tables: same shape as the ODS table plus lineage columns (see 01_create_phase1_bronze.sql).

CREATE TABLE IF NOT EXISTS bronze_db.bronze.manufacturing_batch AS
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
FROM source_pg.ods.manufacturing_batch AS source_row
WHERE FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS bronze_manufacturing_batch_source_row_uidx
    ON bronze_db.bronze.manufacturing_batch ("_source_ods_row_id");

CREATE TABLE IF NOT EXISTS bronze_db.bronze.shipment_line AS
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
FROM source_pg.ods.shipment_line AS source_row
WHERE FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS bronze_shipment_line_source_row_uidx
    ON bronze_db.bronze.shipment_line ("_source_ods_row_id");

CREATE TABLE IF NOT EXISTS bronze_db.bronze.warehouse_inventory AS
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
FROM source_pg.ods.warehouse_inventory AS source_row
WHERE FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS bronze_warehouse_inventory_source_row_uidx
    ON bronze_db.bronze.warehouse_inventory ("_source_ods_row_id");
