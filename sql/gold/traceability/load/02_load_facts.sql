-- Phase 3 fact load. Runs after 01_load_dimensions.sql.
-- 1. new readings -> fact_iot_reading
-- 2. the (date, hour, device) rows touched by those readings are rebuilt in the hourly fact,
--    so a late reading updates its hour instead of being lost
-- 3. fact_lot_trace is rebuilt for every lot (small table; sales and exposure keep changing)

-- one carrier and destination warehouse per shipment
CREATE OR REPLACE TEMP TABLE shipment_header AS
SELECT ShipmentID, any_value(CarrierID) AS CarrierID, any_value(DestinationWarehouseID) AS WarehouseID
FROM silver_db.silver.shipment_line
GROUP BY ShipmentID;

CREATE OR REPLACE TEMP TABLE new_readings AS
SELECT r.*
FROM silver_db.silver.iot_reading AS r
WHERE NOT EXISTS (SELECT 1 FROM gold.fact_iot_reading AS f WHERE f.SensorReadingID = r.SensorReadingID);

-- ---------------------------------------------------------------- fact_iot_reading
INSERT INTO gold.fact_iot_reading
SELECT
    r.SensorReadingID,
    COALESCE(d.DateKey, -1),
    hour(r.EventTimestampUTC),
    COALESCE(dv.DeviceKey, -1),
    COALESCE(z.StorageZoneKey, -1),
    COALESCE(w.WarehouseKey, -1),
    COALESCE(c.CarrierKey, -1),
    COALESCE(j.ReadingStatusKey, -1),
    r.ShipmentID,
    r.SSCC18,
    r.EventTimestampUTC,
    r.IngestionTimestampUTC,
    r.EventSequenceNumber,
    r.TemperatureC,
    r.RelativeHumidityPct,
    r.ShockG,
    r.AllowedMinTempC,
    r.AllowedMaxTempC,
    r.AllowedMaxHumidityPct,
    r.TempDeviationC,
    r.HumidityOverPct,
    r.BatteryLevelPct,
    r.SignalStrengthDbm,
    r.DataLatencySeconds,
    current_timestamp
FROM new_readings AS r
LEFT JOIN gold.dim_date AS d ON d.FullDate = CAST(r.EventTimestampUTC AS DATE)
LEFT JOIN gold.dim_device AS dv ON dv.DeviceID = r.DeviceID
LEFT JOIN gold.dim_storage_zone AS z ON z.StorageZoneID = r.StorageZoneID
LEFT JOIN shipment_header AS sh ON sh.ShipmentID = r.ShipmentID
LEFT JOIN gold.dim_warehouse AS w ON w.WarehouseID = COALESCE(r.WarehouseID, sh.WarehouseID)
LEFT JOIN gold.dim_carrier AS c ON c.CarrierID = sh.CarrierID
LEFT JOIN gold.junk_reading_status AS j ON j.ReadingStatusHash = r.ReadingStatusHash
ORDER BY COALESCE(d.DateKey, -1);

-- ---------------------------------------------------------------- fact_thermal_exposure_hourly
CREATE OR REPLACE TEMP TABLE touched AS
SELECT DISTINCT f.ReadingDateKey, f.TimeOfDayKey, f.DeviceKey
FROM gold.fact_iot_reading AS f
JOIN new_readings AS n ON n.SensorReadingID = f.SensorReadingID;

-- minutes each reading stands for: median gap between readings of the device
CREATE OR REPLACE TEMP TABLE device_interval AS
SELECT f.DeviceKey,
       CAST(COALESCE(median(f.gap), CASE WHEN any_value(v.AssetType) = 'Warehouse zone' THEN 180 ELSE 60 END) AS INTEGER) AS IntervalMin
FROM (
    SELECT DeviceKey,
           date_diff('minute', LAG(EventTimestampUTC) OVER (PARTITION BY DeviceKey ORDER BY EventTimestampUTC),
                     EventTimestampUTC) AS gap
    FROM gold.fact_iot_reading
    WHERE DeviceKey IN (SELECT DeviceKey FROM touched)
) AS f
JOIN gold.dim_device AS v ON v.DeviceKey = f.DeviceKey
GROUP BY f.DeviceKey;

INSERT OR REPLACE INTO gold.fact_thermal_exposure_hourly
SELECT
    f.ReadingDateKey, f.TimeOfDayKey, f.DeviceKey,
    any_value(f.StorageZoneKey), any_value(f.WarehouseKey), any_value(f.CarrierKey), any_value(f.ShipmentID),
    COUNT(*),
    COUNT(*) FILTER (WHERE j.ReadingQuality = 'Valid'),
    COUNT(*) FILTER (WHERE j.ReadingQuality = 'Valid' AND j.BreachType IN ('Temperature', 'Humidity', 'Temperature + humidity')),
    COUNT(*) FILTER (WHERE j.ReadingQuality = 'Valid' AND j.BreachType IN ('Temperature', 'Temperature + humidity')),
    COUNT(*) FILTER (WHERE j.ReadingQuality = 'Valid' AND j.BreachType IN ('Humidity', 'Temperature + humidity')),
    COUNT(*) FILTER (WHERE j.ReadingQuality = 'Valid' AND j.BreachType = 'Shock'),
    COUNT(*) FILTER (WHERE j.AlertSeverity = 'Critical'),
    COUNT(*) FILTER (WHERE j.AlertSeverity = 'Warning'),
    COUNT(*) FILTER (WHERE j.LateArrivalFlag),
    any_value(i.IntervalMin),
    any_value(i.IntervalMin)
        * COUNT(*) FILTER (WHERE j.ReadingQuality = 'Valid' AND j.BreachType IN ('Temperature', 'Humidity', 'Temperature + humidity')),
    MIN(f.TemperatureC), CAST(AVG(f.TemperatureC) AS DECIMAL(5,2)), MAX(f.TemperatureC),
    MAX(f.RelativeHumidityPct), MAX(f.TempDeviationC), MAX(f.ShockG),
    current_timestamp
FROM gold.fact_iot_reading AS f
JOIN touched AS t USING (ReadingDateKey, TimeOfDayKey, DeviceKey)
JOIN gold.junk_reading_status AS j ON j.ReadingStatusKey = f.ReadingStatusKey
JOIN device_interval AS i ON i.DeviceKey = f.DeviceKey
GROUP BY f.ReadingDateKey, f.TimeOfDayKey, f.DeviceKey
ORDER BY f.ReadingDateKey;

-- ---------------------------------------------------------------- fact_lot_trace
CREATE OR REPLACE TEMP TABLE lot_src AS
SELECT WarehouseLotID,
       any_value(ProductionBatchID) AS ProductionBatchID,
       any_value(InboundShipmentID) AS InboundShipmentID,
       any_value(InboundShipmentLineNumber) AS InboundShipmentLineNumber,
       any_value(MedicineID) AS MedicineID,
       any_value(WarehouseID) AS WarehouseID,
       any_value(StorageZoneID) AS StorageZoneID,
       MIN(SnapshotDate) AS ReceiptDate,
       any_value(BatchExpiryDate) AS ExpiryDate,
       SUM(ReceivedQuantityPacks) AS ReceivedPacks
FROM silver_db.silver.warehouse_inventory
GROUP BY WarehouseLotID;

-- breach readings of the lot's zone on the days the lot had a snapshot (zone level, not lot level)
CREATE OR REPLACE TEMP TABLE lot_exposure AS
SELECT d.WarehouseLotID,
       SUM(h.BreachReadingCount) AS ZoneBreachReadings,
       SUM(h.OutOfRangeMinutes) AS ZoneOutOfRangeMinutes
FROM (SELECT DISTINCT WarehouseLotID, StorageZoneID, SnapshotDate FROM silver_db.silver.warehouse_inventory) AS d
JOIN gold.dim_storage_zone AS z ON z.StorageZoneID = d.StorageZoneID
JOIN gold.dim_date AS dd ON dd.FullDate = d.SnapshotDate
JOIN gold.fact_thermal_exposure_hourly AS h
  ON h.StorageZoneKey = z.StorageZoneKey AND h.ExposureDateKey = dd.DateKey
GROUP BY d.WarehouseLotID;

CREATE OR REPLACE TEMP TABLE lot_sales AS
SELECT WarehouseLotID, SUM(QuantitySoldPacks) AS SoldPacks, COUNT(DISTINCT PharmacyKey) AS PharmaciesServed,
       MIN(SalesDateKey) AS FirstSaleDateKey, MAX(SalesDateKey) AS LastSaleDateKey
FROM gold.fact_sales
WHERE WarehouseLotID IS NOT NULL
GROUP BY WarehouseLotID;

CREATE OR REPLACE TEMP TABLE shipment_shock AS
SELECT ShipmentID, SUM(ShockEventCount) AS ShockEvents
FROM gold.fact_thermal_exposure_hourly
WHERE ShipmentID IS NOT NULL
GROUP BY ShipmentID;

INSERT OR REPLACE INTO gold.fact_lot_trace
SELECT
    l.WarehouseLotID, l.ProductionBatchID, l.InboundShipmentID, l.InboundShipmentLineNumber,
    COALESCE(dl.DispatchDateKey, -1),
    COALESCE(dl.ActualDeliveryDateKey, -1),
    COALESCE(rd.DateKey, -1),
    COALESCE(s.FirstSaleDateKey, -1),
    COALESCE(s.LastSaleDateKey, -1),
    COALESCE(ed.DateKey, -1),
    COALESCE(m.MedicineKey, -1),
    COALESCE(dl.OriginPlantKey, -1),
    COALESCE(c.CarrierKey, -1),
    COALESCE(w.WarehouseKey, -1),
    COALESCE(z.StorageZoneKey, -1),
    COALESCE(j.TraceStatusKey, -1),
    l.ReceivedPacks,
    COALESCE(s.SoldPacks, 0),
    COALESCE(s.PharmaciesServed, 0),
    COALESCE(e.ZoneBreachReadings, 0),
    COALESCE(e.ZoneOutOfRangeMinutes, 0),
    COALESCE(sk.ShockEvents, 0),
    current_timestamp
FROM lot_src AS l
LEFT JOIN gold.fact_manufacturer_delivery AS dl
  ON dl.ShipmentID = l.InboundShipmentID AND dl.ShipmentLineNumber = l.InboundShipmentLineNumber
LEFT JOIN gold.dim_carrier AS c ON c.CarrierID = dl.CarrierID
LEFT JOIN gold.dim_date AS rd ON rd.FullDate = l.ReceiptDate
LEFT JOIN gold.dim_date AS ed ON ed.FullDate = l.ExpiryDate
LEFT JOIN gold.dim_medicine AS m
  ON m.MedicineID = l.MedicineID AND l.ReceiptDate BETWEEN m.EffectiveFromDate AND m.EffectiveToDate
LEFT JOIN gold.dim_warehouse AS w ON w.WarehouseID = l.WarehouseID
LEFT JOIN gold.dim_storage_zone AS z ON z.StorageZoneID = l.StorageZoneID
LEFT JOIN lot_exposure AS e ON e.WarehouseLotID = l.WarehouseLotID
LEFT JOIN lot_sales AS s ON s.WarehouseLotID = l.WarehouseLotID
LEFT JOIN shipment_shock AS sk ON sk.ShipmentID = l.InboundShipmentID
LEFT JOIN gold.junk_trace_status AS j
  ON j.ExposureStatus = CASE WHEN NOT COALESCE(z.HasLogger, FALSE) THEN 'Not monitored'
                             WHEN COALESCE(e.ZoneBreachReadings, 0) > 0 THEN 'Monitored - excursion'
                             ELSE 'Monitored - clean' END
 AND j.StorageClass = CASE WHEN z.ZoneType = 'Cold chain' THEN 'Cold chain' ELSE 'Ambient' END
ORDER BY COALESCE(rd.DateKey, -1);
