-- Phase 3 incremental dimension load: Silver -> Gold. Runs after the Phase 2 dimension load.
-- New surrogate key = current max key + row number; existing keys never change. All SCD1.

-- ---------------------------------------------------------------- unknown members (-1)
INSERT OR IGNORE INTO gold.dim_time_of_day VALUES (-1, NULL, 'Unknown', 'Unknown');
INSERT OR IGNORE INTO gold.dim_storage_zone (StorageZoneKey, StorageZoneID, WarehouseKey, ZoneType, StorageCondition, HasLogger, ZoneSource)
VALUES (-1, 'NOT APPLICABLE', -1, 'In transit', 'Not applicable', FALSE, 'Not applicable');
INSERT OR IGNORE INTO gold.dim_device VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown');
INSERT OR IGNORE INTO gold.dim_carrier VALUES (-1, 'NOT APPLICABLE', 'Not applicable', 'Not applicable');
INSERT OR IGNORE INTO gold.junk_reading_status (ReadingStatusKey, ReadingStatusHash, AlertSeverity, ReadingQuality, BreachType)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', 'Unknown');
INSERT OR IGNORE INTO gold.junk_trace_status VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown');

-- ---------------------------------------------------------------- dim_time_of_day (24 fixed rows)
INSERT OR IGNORE INTO gold.dim_time_of_day
SELECT h, h, lpad(h::VARCHAR, 2, '0') || ':00',
       CASE WHEN h < 6 THEN 'Night' WHEN h < 12 THEN 'Morning' WHEN h < 18 THEN 'Afternoon' ELSE 'Evening' END
FROM range(0, 24) AS t(h);

-- ---------------------------------------------------------------- junk_trace_status (6 fixed rows)
INSERT OR IGNORE INTO gold.junk_trace_status
SELECT ROW_NUMBER() OVER (ORDER BY e.s, c.s), MD5(CONCAT_WS(CHR(31), e.s, c.s)), e.s, c.s
FROM (VALUES ('Monitored - clean'), ('Monitored - excursion'), ('Not monitored')) AS e(s)
CROSS JOIN (VALUES ('Ambient'), ('Cold chain')) AS c(s);

-- ---------------------------------------------------------------- dim_carrier (from the shipment lines)
CREATE OR REPLACE TEMP TABLE carrier_src AS
SELECT s.CarrierID, s.CarrierName, p.TransportMode
FROM silver_db.silver.shipment_line AS s
JOIN silver_db.silver.shipment_profile AS p ON p.ShipmentProfileHash = s.ShipmentProfileHash
WHERE s.CarrierID IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY s.CarrierID ORDER BY s._source_ingested_at DESC, s._source_ods_row_id DESC) = 1;

INSERT INTO gold.dim_carrier
SELECT (SELECT COALESCE(MAX(CarrierKey), 0) FROM gold.dim_carrier WHERE CarrierKey > 0)
           + ROW_NUMBER() OVER (ORDER BY c.CarrierID),
       c.CarrierID, c.CarrierName, c.TransportMode
FROM carrier_src AS c
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_carrier AS g WHERE g.CarrierID = c.CarrierID);

UPDATE gold.dim_carrier AS g
SET CarrierName = c.CarrierName, TransportMode = c.TransportMode
FROM carrier_src AS c
WHERE g.CarrierID = c.CarrierID
  AND (g.CarrierName IS DISTINCT FROM c.CarrierName OR g.TransportMode IS DISTINCT FROM c.TransportMode);

-- ---------------------------------------------------------------- dim_device
CREATE OR REPLACE TEMP TABLE device_src AS
SELECT DeviceID, DeviceType, AssetType
FROM silver_db.silver.iot_reading
QUALIFY ROW_NUMBER() OVER (PARTITION BY DeviceID ORDER BY EventTimestampUTC DESC) = 1;

INSERT INTO gold.dim_device
SELECT (SELECT COALESCE(MAX(DeviceKey), 0) FROM gold.dim_device WHERE DeviceKey > 0)
           + ROW_NUMBER() OVER (ORDER BY d.DeviceID),
       d.DeviceID, d.DeviceType, d.AssetType
FROM device_src AS d
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_device AS g WHERE g.DeviceID = d.DeviceID);

-- ---------------------------------------------------------------- dim_storage_zone (04 zones + 07 logger zones)
CREATE OR REPLACE TEMP TABLE zone_src AS
WITH z04 AS (
    SELECT StorageZoneID, any_value(WarehouseID) AS WarehouseID, any_value(StorageCondition) AS StorageCondition
    FROM silver_db.silver.warehouse_inventory
    WHERE StorageZoneID IS NOT NULL
    GROUP BY StorageZoneID
),
z07 AS (
    SELECT StorageZoneID, any_value(WarehouseID) AS WarehouseID,
           MIN(AllowedMinTempC) AS MinT, MAX(AllowedMaxTempC) AS MaxT, MAX(AllowedMaxHumidityPct) AS MaxH
    FROM silver_db.silver.iot_reading
    WHERE StorageZoneID IS NOT NULL
    GROUP BY StorageZoneID
),
u AS (
    SELECT COALESCE(a.StorageZoneID, b.StorageZoneID) AS StorageZoneID,
           COALESCE(a.WarehouseID, b.WarehouseID) AS WarehouseID,
           COALESCE(a.StorageCondition,
                    CASE WHEN b.StorageZoneID LIKE '%COLD%' THEN '2-8 C' ELSE '15-25 C' END) AS StorageCondition,
           b.MinT, b.MaxT, b.MaxH,
           b.StorageZoneID IS NOT NULL AS HasLogger,
           CASE WHEN a.StorageZoneID IS NOT NULL AND b.StorageZoneID IS NOT NULL THEN 'Warehouse + logger'
                WHEN a.StorageZoneID IS NOT NULL THEN 'Warehouse only' ELSE 'Logger only' END AS ZoneSource
    FROM z04 AS a
    FULL JOIN z07 AS b ON b.StorageZoneID = a.StorageZoneID
)
SELECT u.StorageZoneID,
       COALESCE(w.WarehouseKey, -1) AS WarehouseKey,
       CASE WHEN u.StorageCondition = '2-8 C' THEN 'Cold chain' ELSE 'Ambient' END AS ZoneType,
       u.StorageCondition,
       COALESCE(u.MinT, CASE WHEN u.StorageCondition = '2-8 C' THEN 2 ELSE 15 END) AS ZoneMinTempC,
       COALESCE(u.MaxT, CASE WHEN u.StorageCondition = '2-8 C' THEN 8 ELSE 25 END) AS ZoneMaxTempC,
       COALESCE(u.MaxH, CASE WHEN u.StorageCondition = '2-8 C' THEN 75 ELSE 65 END) AS ZoneMaxHumidityPct,
       u.HasLogger, u.ZoneSource
FROM u
LEFT JOIN gold.dim_warehouse AS w ON w.WarehouseID = u.WarehouseID;

INSERT INTO gold.dim_storage_zone
SELECT (SELECT COALESCE(MAX(StorageZoneKey), 0) FROM gold.dim_storage_zone WHERE StorageZoneKey > 0)
           + ROW_NUMBER() OVER (ORDER BY z.StorageZoneID),
       z.*
FROM zone_src AS z
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_storage_zone AS g WHERE g.StorageZoneID = z.StorageZoneID);

UPDATE gold.dim_storage_zone AS g
SET WarehouseKey = z.WarehouseKey, ZoneType = z.ZoneType, StorageCondition = z.StorageCondition,
    ZoneMinTempC = z.ZoneMinTempC, ZoneMaxTempC = z.ZoneMaxTempC, ZoneMaxHumidityPct = z.ZoneMaxHumidityPct,
    HasLogger = z.HasLogger, ZoneSource = z.ZoneSource
FROM zone_src AS z
WHERE g.StorageZoneID = z.StorageZoneID
  AND (g.HasLogger IS DISTINCT FROM z.HasLogger OR g.ZoneSource IS DISTINCT FROM z.ZoneSource
       OR g.WarehouseKey IS DISTINCT FROM z.WarehouseKey OR g.ZoneMaxTempC IS DISTINCT FROM z.ZoneMaxTempC);

-- ---------------------------------------------------------------- junk_reading_status
INSERT INTO gold.junk_reading_status
SELECT (SELECT COALESCE(MAX(ReadingStatusKey), 0) FROM gold.junk_reading_status WHERE ReadingStatusKey > 0)
           + ROW_NUMBER() OVER (ORDER BY s.ReadingStatusHash),
       s.*
FROM (
    SELECT DISTINCT ReadingStatusHash, AlertSeverity, ReadingQuality, BreachType,
           COALESCE(DoorOpenFlag, FALSE), COALESCE(LateArrivalFlag, FALSE)
    FROM silver_db.silver.iot_reading
) AS s
WHERE NOT EXISTS (SELECT 1 FROM gold.junk_reading_status AS g WHERE g.ReadingStatusHash = s.ReadingStatusHash);
