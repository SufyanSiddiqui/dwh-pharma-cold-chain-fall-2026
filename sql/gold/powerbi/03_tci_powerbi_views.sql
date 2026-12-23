-- Phase 3 (TCI) Power BI views: 3 facts + 4 shared dimensions, 11 relationships.
--
--   tci_exposure    fact: one row per logger per hour (fact_thermal_exposure_hourly)
--   tci_deliveries  fact: one row per plant-to-warehouse shipment line (Phase 2 fact, seen by carrier)
--   tci_lots        fact: one row per warehouse lot, from dispatch to last sale (fact_lot_trace)
--   tci_date        dim: the days covered by the three facts
--   tci_warehouse   dim: warehouse with city, state and region
--   tci_zone        dim: storage zone, its type and whether it has a logger
--   tci_carrier     dim: carrier and transport mode
--
-- Small attributes (device type, OTIF, medicine, plant, exposure status) are flattened into the facts,
-- so the model stays at 7 tables. Only text, whole numbers, doubles, dates and timestamps are exposed.

CREATE SCHEMA IF NOT EXISTS gold.powerbi;

-- ---------------------------------------------------------------- facts
CREATE OR REPLACE VIEW gold.powerbi.tci_exposure AS
SELECT
    f.ExposureDateKey AS DateKey,
    f.TimeOfDayKey,
    f.WarehouseKey,
    f.StorageZoneKey,
    f.CarrierKey,
    v.DeviceID,
    v.AssetType,
    t.HourLabel,
    t.DayPart,
    COALESCE(f.ShipmentID, '')          AS ShipmentID,
    f.ReadingCount,
    f.ValidReadingCount,
    f.BreachReadingCount,
    f.TempBreachCount,
    f.HumidityBreachCount,
    f.ShockEventCount,
    f.CriticalAlertCount,
    f.WarningAlertCount,
    f.LateReadingCount,
    f.OutOfRangeMinutes,
    CAST(f.MinTempC AS DOUBLE)          AS MinTempC,
    CAST(f.AvgTempC AS DOUBLE)          AS AvgTempC,
    CAST(f.MaxTempC AS DOUBLE)          AS MaxTempC,
    CAST(f.MaxHumidityPct AS DOUBLE)    AS MaxHumidityPct,
    CAST(f.MaxTempDeviationC AS DOUBLE) AS MaxTempDeviationC,
    CAST(f.MaxShockG AS DOUBLE)         AS MaxShockG
FROM gold.main.fact_thermal_exposure_hourly AS f
JOIN gold.main.dim_device AS v ON v.DeviceKey = f.DeviceKey
JOIN gold.main.dim_time_of_day AS t ON t.TimeOfDayKey = f.TimeOfDayKey;

CREATE OR REPLACE VIEW gold.powerbi.tci_deliveries AS
SELECT
    f.ActualDeliveryDateKey               AS DateKey,
    f.DestinationWarehouseKey             AS WarehouseKey,
    COALESCE(c.CarrierKey, -1)            AS CarrierKey,
    f.ShipmentID,
    CASE WHEN j.OTIFFlag THEN 'Yes' ELSE 'No' END AS OTIF,
    CAST(CASE WHEN j.OTIFFlag THEN 1 ELSE 0 END AS INTEGER) AS OtifLine,
    f.ShippedQuantityPacks                AS ShippedPacks,
    CAST(f.FreightCostUSD AS DOUBLE)      AS FreightCostUSD,
    CAST(f.TransitHours AS DOUBLE)        AS TransitHours
FROM gold.main.fact_manufacturer_delivery AS f
JOIN gold.main.junk_shipment_profile AS j ON j.ShipmentProfileKey = f.ShipmentProfileKey
LEFT JOIN gold.main.dim_carrier AS c ON c.CarrierID = f.CarrierID;

CREATE OR REPLACE VIEW gold.powerbi.tci_lots AS
SELECT
    f.LotReceiptDateKey                   AS DateKey,
    f.WarehouseKey,
    f.StorageZoneKey,
    f.CarrierKey,
    f.WarehouseLotID,
    f.ProductionBatchID,
    COALESCE(m.GenericName, 'Unknown')    AS Medicine,
    COALESCE(p.PlantName, 'Unknown')      AS Plant,
    j.ExposureStatus,
    j.StorageClass,
    rd.FullDate                           AS ReceiptDate,
    fs.FullDate                           AS FirstSaleDate,
    ls.FullDate                           AS LastSaleDate,
    ed.FullDate                           AS ExpiryDate,
    f.ReceivedPacks,
    f.SoldPacks,
    f.PharmaciesServed,
    f.ZoneBreachReadings,
    f.ZoneOutOfRangeMinutes,
    f.TransitShockEvents
FROM gold.main.fact_lot_trace AS f
JOIN gold.main.junk_trace_status AS j ON j.TraceStatusKey = f.TraceStatusKey
LEFT JOIN gold.main.dim_medicine AS m ON m.MedicineKey = f.MedicineKey
LEFT JOIN gold.main.dim_plant AS p ON p.PlantKey = f.PlantKey
LEFT JOIN gold.main.dim_date AS rd ON rd.DateKey = f.LotReceiptDateKey
LEFT JOIN gold.main.dim_date AS fs ON fs.DateKey = f.FirstSaleDateKey
LEFT JOIN gold.main.dim_date AS ls ON ls.DateKey = f.LastSaleDateKey
LEFT JOIN gold.main.dim_date AS ed ON ed.DateKey = f.ExpiryDateKey;

-- ---------------------------------------------------------------- dimensions
CREATE OR REPLACE VIEW gold.powerbi.tci_date AS
WITH used AS (
    SELECT ExposureDateKey AS DateKey FROM gold.main.fact_thermal_exposure_hourly
    UNION ALL SELECT ActualDeliveryDateKey FROM gold.main.fact_manufacturer_delivery
    UNION ALL SELECT LotReceiptDateKey FROM gold.main.fact_lot_trace
)
SELECT DateKey, FullDate, MonthStartDate, YearMonth, YearQuarter,
       CAST(MonthNum AS INTEGER) AS MonthNum, MonthName, CAST(Year AS INTEGER) AS Year
FROM gold.main.dim_date
WHERE DateKey BETWEEN (SELECT MIN(DateKey) FROM used WHERE DateKey > 0)
                  AND (SELECT MAX(DateKey) FROM used);

-- -1 kept: shipment loggers in transit have no warehouse until delivery is known
CREATE OR REPLACE VIEW gold.powerbi.tci_warehouse AS
SELECT w.WarehouseKey,
       CASE WHEN w.WarehouseKey = -1 THEN 'Unknown' ELSE w.WarehouseName END AS Warehouse,
       COALESCE(l.City, 'Unknown')   AS City,
       COALESCE(l.State, 'Unknown')  AS State,
       COALESCE(l.Region, 'Unknown') AS Region
FROM gold.main.dim_warehouse AS w
LEFT JOIN gold.main.dim_location AS l ON l.LocationKey = w.LocationKey;

CREATE OR REPLACE VIEW gold.powerbi.tci_zone AS
SELECT StorageZoneKey,
       StorageZoneID                    AS Zone,
       ZoneType,
       StorageCondition,
       CASE WHEN HasLogger THEN 'Yes' ELSE 'No' END AS HasLogger,
       ZoneSource,
       CAST(ZoneMinTempC AS DOUBLE)     AS ZoneMinTempC,
       CAST(ZoneMaxTempC AS DOUBLE)     AS ZoneMaxTempC
FROM gold.main.dim_storage_zone;

CREATE OR REPLACE VIEW gold.powerbi.tci_carrier AS
SELECT CarrierKey, CarrierName AS Carrier, TransportMode
FROM gold.main.dim_carrier;
