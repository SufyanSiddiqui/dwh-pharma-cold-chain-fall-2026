-- Phase 3 ODS table (07 IoT readings: warehouse zone loggers and shipment loggers).
-- Same layout as Phase 1 and 2: every source column as TEXT, plus load metadata.

CREATE TABLE IF NOT EXISTS ods.iot_reading (
    "_ods_row_id" BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    "SensorReadingID" TEXT,
    "DeviceID" TEXT,
    "DeviceType" TEXT,
    "AssetType" TEXT,
    "ShipmentID" TEXT,
    "SSCC18" TEXT,
    "WarehouseID" TEXT,
    "StorageZoneID" TEXT,
    "EventTimestampUTC" TEXT,
    "IngestionTimestampUTC" TEXT,
    "EventSequenceNumber" TEXT,
    "TemperatureC" TEXT,
    "RelativeHumidityPct" TEXT,
    "Latitude" TEXT,
    "Longitude" TEXT,
    "DoorOpenFlag" TEXT,
    "ShockG" TEXT,
    "BatteryLevelPct" TEXT,
    "SignalStrengthDbm" TEXT,
    "StorageMinTempC" TEXT,
    "StorageMaxTempC" TEXT,
    "MaxHumidityPct" TEXT,
    "TemperatureBreachFlag" TEXT,
    "HumidityBreachFlag" TEXT,
    "ThresholdBreachFlag" TEXT,
    "AlertSeverity" TEXT,
    "ReadingQuality" TEXT,
    "DataLatencySeconds" TEXT,
    "LateArrivalFlag" TEXT,
    "SourceStream" TEXT,
    "_batch_id" UUID NOT NULL,
    "_source_file" TEXT NOT NULL,
    "_ingested_at" TIMESTAMPTZ NOT NULL,
    "_source_row_number" BIGINT NOT NULL CHECK ("_source_row_number" > 0)
);

CREATE INDEX IF NOT EXISTS iot_reading_ingested_at_batch_idx
    ON ods.iot_reading ("_ingested_at", "_batch_id");
