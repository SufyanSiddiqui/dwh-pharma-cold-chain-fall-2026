-- 07_iot_streaming_data: one row per sensor reading (24 warehouse zone loggers, one logger per shipment).
CREATE OR REPLACE TEMP TABLE iot_assessed AS
WITH parsed AS (
    SELECT
        *,
        NULLIF(TRIM("SensorReadingID"), '') AS reading_id,
        NULLIF(TRIM("DeviceID"), '') AS device_id,
        NULLIF(TRIM("DeviceType"), '') AS device_type,
        CASE NULLIF(TRIM("AssetType"), '') WHEN 'WarehouseZone' THEN 'Warehouse zone'
                                            WHEN 'Shipment' THEN 'Shipment' END AS asset_type,
        NULLIF(TRIM("ShipmentID"), '') AS shipment_id,
        NULLIF(TRIM("SSCC18"), '') AS sscc18,
        NULLIF(TRIM("WarehouseID"), '') AS warehouse_id,
        NULLIF(TRIM("StorageZoneID"), '') AS zone_id,
        TRY_CAST(replace(replace(NULLIF(TRIM("EventTimestampUTC"), ''), 'T', ' '), 'Z', '') AS TIMESTAMP) AS event_ts,
        TRY_CAST(replace(replace(NULLIF(TRIM("IngestionTimestampUTC"), ''), 'T', ' '), 'Z', '') AS TIMESTAMP) AS ingest_ts,
        TRY_CAST(NULLIF(TRIM("EventSequenceNumber"), '') AS INTEGER) AS sequence_no,
        TRY_CAST(NULLIF(TRIM("TemperatureC"), '') AS DECIMAL(5,2)) AS temp_c,
        TRY_CAST(NULLIF(TRIM("RelativeHumidityPct"), '') AS DECIMAL(5,2)) AS humidity,
        TRY_CAST(NULLIF(TRIM("ShockG"), '') AS DECIMAL(6,3)) AS shock_g,
        TRY_CAST(NULLIF(TRIM("BatteryLevelPct"), '') AS DECIMAL(5,1)) AS battery,
        TRY_CAST(NULLIF(TRIM("SignalStrengthDbm"), '') AS INTEGER) AS signal_dbm,
        TRY_CAST(NULLIF(TRIM("StorageMinTempC"), '') AS DECIMAL(5,2)) AS min_temp,
        TRY_CAST(NULLIF(TRIM("StorageMaxTempC"), '') AS DECIMAL(5,2)) AS max_temp,
        TRY_CAST(NULLIF(TRIM("MaxHumidityPct"), '') AS DECIMAL(5,2)) AS max_humidity,
        TRY_CAST(NULLIF(TRIM("DataLatencySeconds"), '') AS INTEGER) AS latency_s,
        CASE UPPER(NULLIF(TRIM("TemperatureBreachFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS src_temp_breach,
        CASE UPPER(NULLIF(TRIM("HumidityBreachFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS src_humidity_breach,
        CASE UPPER(NULLIF(TRIM("ThresholdBreachFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS threshold_breach,
        CASE UPPER(NULLIF(TRIM("DoorOpenFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS door_open,
        CASE UPPER(NULLIF(TRIM("LateArrivalFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS late_arrival,
        NULLIF(TRIM("AlertSeverity"), '') AS alert_severity,
        NULLIF(TRIM("ReadingQuality"), '') AS reading_quality
    FROM bronze_source.bronze.iot_reading
    WHERE "_source_batch_id" = getvariable('source_batch_id')
       -- retry readings that were only waiting for their shipment line to be loaded
       OR "_source_ods_row_id" IN (
           SELECT held.source_ods_row_id
           FROM silver_db.silver.quarantine_rows AS held
           WHERE held.source_table = 'ods.iot_reading'
             AND held.reason_codes = 'SHIPMENT_NOT_FOUND'
             AND held.source_batch_id <> getvariable('source_batch_id')
       )
),
assessed AS (
    SELECT *,
        CONCAT_WS('|',
            CASE WHEN reading_id IS NULL THEN 'READING_ID_REQUIRED' END,
            CASE WHEN device_id IS NULL THEN 'DEVICE_ID_REQUIRED' END,
            CASE WHEN asset_type IS NULL THEN 'ASSET_TYPE_REQUIRED' END,
            CASE WHEN event_ts IS NULL THEN 'EVENT_TIME_INVALID' END,
            CASE WHEN event_ts < TIMESTAMP '2023-01-01' THEN 'EVENT_TIME_INVALID' END,
            CASE WHEN ingest_ts < event_ts THEN 'EVENT_AFTER_INGESTION' END,
            CASE WHEN temp_c IS NULL THEN 'TEMPERATURE_INVALID' END,
            CASE WHEN humidity IS NULL THEN 'HUMIDITY_INVALID' END,
            CASE WHEN temp_c NOT BETWEEN -40 AND 60 THEN 'TEMPERATURE_OUT_OF_SENSOR_RANGE' END,
            CASE WHEN humidity NOT BETWEEN 0 AND 100 THEN 'HUMIDITY_OUT_OF_RANGE' END,
            CASE WHEN battery NOT BETWEEN 0 AND 100 THEN 'BATTERY_OUT_OF_RANGE' END,
            CASE WHEN shock_g < 0 THEN 'SHOCK_NEGATIVE' END,
            CASE WHEN min_temp IS NULL OR max_temp IS NULL OR max_humidity IS NULL OR min_temp > max_temp
                 THEN 'READING_LIMITS_INVALID' END,
            CASE WHEN asset_type = 'Warehouse zone' AND (warehouse_id IS NULL OR zone_id IS NULL OR shipment_id IS NOT NULL)
                 THEN 'ASSET_KEYS_INVALID'
                 WHEN asset_type = 'Shipment' AND (shipment_id IS NULL OR zone_id IS NOT NULL)
                 THEN 'ASSET_KEYS_INVALID' END,
            CASE WHEN warehouse_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.warehouse AS w WHERE w."WarehouseID" = parsed.warehouse_id
            ) THEN 'WAREHOUSE_NOT_FOUND' END,
            CASE WHEN shipment_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.shipment_line AS s WHERE s."ShipmentID" = parsed.shipment_id
            ) THEN 'SHIPMENT_NOT_FOUND' END,
            CASE WHEN alert_severity NOT IN ('Normal', 'Warning', 'Critical') OR alert_severity IS NULL
                 THEN 'ALERT_SEVERITY_INVALID' END,
            CASE WHEN reading_quality NOT IN ('Valid', 'Suspect') OR reading_quality IS NULL
                 THEN 'READING_QUALITY_INVALID' END,
            CASE WHEN threshold_breach IS NULL THEN 'INVALID_FLAG' END
        ) AS reason_codes,
        temp_c < min_temp OR temp_c > max_temp AS temp_breach,
        humidity > max_humidity AS humidity_breach
    FROM parsed
)
SELECT * FROM assessed;

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.iot_reading', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number", reason_codes, current_timestamp
FROM iot_assessed
WHERE reason_codes <> '';

CREATE OR REPLACE TEMP TABLE iot_ranked AS
SELECT *,
    ROW_NUMBER() OVER (PARTITION BY reading_id ORDER BY "_source_ingested_at", "_source_ods_row_id") AS reading_rank
FROM iot_assessed
WHERE reason_codes = '';

-- the first copy wins: a replayed micro-batch adds nothing
INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.iot_reading', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number",
       CASE WHEN reading_rank > 1 THEN 'DUPLICATE_READING_IN_BATCH' ELSE 'DUPLICATE_READING_ALREADY_LOADED' END,
       current_timestamp
FROM iot_ranked AS r
WHERE reading_rank > 1
   OR EXISTS (SELECT 1 FROM silver_db.silver.iot_reading AS s
              WHERE s."SensorReadingID" = r.reading_id AND s."_source_ods_row_id" <> r."_source_ods_row_id");

CREATE OR REPLACE TEMP TABLE iot_valid AS
SELECT *,
    CASE WHEN temp_breach AND humidity_breach THEN 'Temperature + humidity'
         WHEN temp_breach THEN 'Temperature'
         WHEN humidity_breach THEN 'Humidity'
         WHEN threshold_breach THEN 'Shock'
         ELSE 'None' END AS breach_type
FROM iot_ranked AS r
WHERE reading_rank = 1
  AND NOT EXISTS (SELECT 1 FROM silver_db.silver.iot_reading AS s
                  WHERE s."SensorReadingID" = r.reading_id AND s."_source_ods_row_id" <> r."_source_ods_row_id");

DELETE FROM silver_db.silver.quarantine_rows
WHERE source_table = 'ods.iot_reading'
  AND source_ods_row_id IN (SELECT "_source_ods_row_id" FROM iot_valid);

-- warnings: the row is kept and our recomputed flags are used
INSERT OR REPLACE INTO silver_db.silver.dq_warnings
SELECT 'ods.iot_reading', "_source_ods_row_id", "_source_batch_id", 'BREACH_FLAG_MISMATCH',
       'source temperature/humidity flags differ from the limits on the reading', current_timestamp
FROM iot_valid
WHERE src_temp_breach IS DISTINCT FROM temp_breach OR src_humidity_breach IS DISTINCT FROM humidity_breach;

INSERT OR REPLACE INTO silver_db.silver.dq_warnings
SELECT 'ods.iot_reading', "_source_ods_row_id", "_source_batch_id", 'LATE_FLAG_MISMATCH',
       'LateArrivalFlag does not match DataLatencySeconds > 300', current_timestamp
FROM iot_valid
WHERE late_arrival IS DISTINCT FROM (latency_s > 300);

INSERT OR REPLACE INTO silver_db.silver.iot_reading
SELECT
    reading_id, device_id, device_type, asset_type, shipment_id, sscc18, warehouse_id, zone_id,
    event_ts, ingest_ts, sequence_no, temp_c, humidity, shock_g, battery, signal_dbm,
    min_temp, max_temp, max_humidity, temp_breach, humidity_breach, threshold_breach, breach_type,
    GREATEST(min_temp - temp_c, temp_c - max_temp, 0),
    GREATEST(humidity - max_humidity, 0),
    door_open, alert_severity, reading_quality, latency_s, late_arrival,
    MD5(CONCAT_WS(CHR(31), alert_severity, reading_quality, breach_type,
                  COALESCE(door_open, FALSE)::VARCHAR, COALESCE(late_arrival, FALSE)::VARCHAR)),
    "_source_ods_row_id", "_source_batch_id", "_source_file", "_source_row_number", "_source_ingested_at"
FROM iot_valid;

INSERT INTO silver_db.silver.processed_bronze_batches
SELECT
    'ods.iot_reading',
    getvariable('source_batch_id'),
    getvariable('silver_batch_id'),
    (SELECT COUNT(*) FROM bronze_source.bronze.iot_reading
     WHERE "_source_batch_id" = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM iot_valid),
    (SELECT COUNT(*) FROM silver_db.silver.quarantine_rows
     WHERE source_table = 'ods.iot_reading'
       AND source_batch_id = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM silver_db.silver.dq_warnings
     WHERE source_table = 'ods.iot_reading'
       AND source_batch_id = getvariable('source_batch_id')),
    current_timestamp
ON CONFLICT (source_table, source_batch_id) DO NOTHING;
