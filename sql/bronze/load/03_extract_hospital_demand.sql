INSERT INTO bronze_db.bronze.hospital_demand
SELECT
    source_row.* EXCLUDE (
        "_ods_row_id", "_batch_id", "_source_file", "_ingested_at",
        "_source_row_number"
    ),
    source_row."_ods_row_id" AS "_source_ods_row_id",
    source_row."_batch_id"::VARCHAR AS "_source_batch_id",
    source_row."_source_file",
    source_row."_ingested_at" AS "_source_ingested_at",
    source_row."_source_row_number",
    getvariable('extract_batch_id') AS "_extract_batch_id",
    current_timestamp AS "_extracted_at",
    'ods.hospital_demand' AS "_source_table"
FROM source_pg.ods.hospital_demand AS source_row
JOIN source_pg.observability.batch_load_log AS batch_log
  ON batch_log.batch_id = source_row."_batch_id"
 AND batch_log.source_table = 'ods.hospital_demand'
 AND batch_log.status = 'succeeded'
WHERE source_row."_batch_id"::VARCHAR = getvariable('source_batch_id')
  AND NOT EXISTS (
      SELECT 1
      FROM bronze_db.bronze.hospital_demand AS existing
      WHERE existing."_source_ods_row_id" = source_row."_ods_row_id"
  );

INSERT INTO bronze_db.metadata.extracted_batches
SELECT
    'ods.hospital_demand',
    getvariable('source_batch_id'),
    getvariable('extract_batch_id'),
    count(*),
    current_timestamp
FROM bronze_db.bronze.hospital_demand
WHERE "_source_batch_id" = getvariable('source_batch_id')
ON CONFLICT (source_table, source_batch_id) DO NOTHING;
