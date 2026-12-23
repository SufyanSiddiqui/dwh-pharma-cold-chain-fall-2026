-- Phase 3 Silver table: one validated row per IoT reading (07), typed and with derived breach fields.
-- The source breach flags are recomputed from the limits carried on each reading.

CREATE TABLE IF NOT EXISTS silver_db.silver.iot_reading (
    "SensorReadingID"       VARCHAR PRIMARY KEY,
    "DeviceID"              VARCHAR NOT NULL,
    "DeviceType"            VARCHAR,
    "AssetType"             VARCHAR NOT NULL,      -- 'Warehouse zone' or 'Shipment'
    "ShipmentID"            VARCHAR,
    "SSCC18"                VARCHAR(18),
    "WarehouseID"           VARCHAR,
    "StorageZoneID"         VARCHAR,
    "EventTimestampUTC"     TIMESTAMP NOT NULL,
    "IngestionTimestampUTC" TIMESTAMP,
    "EventSequenceNumber"   INTEGER,
    "TemperatureC"          DECIMAL(5,2) NOT NULL,
    "RelativeHumidityPct"   DECIMAL(5,2) NOT NULL,
    "ShockG"                DECIMAL(6,3),
    "BatteryLevelPct"       DECIMAL(5,1),
    "SignalStrengthDbm"     INTEGER,
    "AllowedMinTempC"       DECIMAL(5,2) NOT NULL,
    "AllowedMaxTempC"       DECIMAL(5,2) NOT NULL,
    "AllowedMaxHumidityPct" DECIMAL(5,2) NOT NULL,
    "TemperatureBreachFlag" BOOLEAN NOT NULL,      -- recomputed from the limits
    "HumidityBreachFlag"    BOOLEAN NOT NULL,
    "ThresholdBreachFlag"   BOOLEAN NOT NULL,      -- source flag: also fires on shock
    "BreachType"            VARCHAR NOT NULL,      -- None / Temperature / Humidity / Temperature + humidity / Shock
    "TempDeviationC"        DECIMAL(5,2) NOT NULL,
    "HumidityOverPct"       DECIMAL(5,2) NOT NULL,
    "DoorOpenFlag"          BOOLEAN,
    "AlertSeverity"         VARCHAR NOT NULL,
    "ReadingQuality"        VARCHAR NOT NULL,
    "DataLatencySeconds"    INTEGER,
    "LateArrivalFlag"       BOOLEAN,
    "ReadingStatusHash"     VARCHAR NOT NULL,
    "_source_ods_row_id"    BIGINT NOT NULL,
    "_source_batch_id"      VARCHAR NOT NULL,
    "_source_file"          VARCHAR NOT NULL,
    "_source_row_number"    BIGINT NOT NULL,
    "_source_ingested_at"   TIMESTAMPTZ NOT NULL
);
