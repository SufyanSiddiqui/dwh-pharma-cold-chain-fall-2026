-- Phase 3 pre-aggregated summary tables, rebuilt after every Gold load (same idea as 02_ier_summary_tables.sql).

-- Zone excursions per month x warehouse x zone type (Q1). Zone loggers only.
CREATE OR REPLACE TABLE gold.agg_excursion_month AS
SELECT d.YearMonth, l.Region, w.WarehouseName, z.ZoneType,
       SUM(f.ValidReadingCount)  AS ValidReadings,
       SUM(f.BreachReadingCount) AS BreachReadings,
       SUM(f.OutOfRangeMinutes)  AS OutOfRangeMinutes,
       SUM(f.CriticalAlertCount) AS CriticalAlerts
FROM gold.fact_thermal_exposure_hourly AS f
JOIN gold.dim_date         AS d ON d.DateKey = f.ExposureDateKey
JOIN gold.dim_warehouse    AS w ON w.WarehouseKey = f.WarehouseKey
JOIN gold.dim_location     AS l ON l.LocationKey = w.LocationKey
JOIN gold.dim_storage_zone AS z ON z.StorageZoneKey = f.StorageZoneKey
JOIN gold.dim_device       AS v ON v.DeviceKey = f.DeviceKey
WHERE v.AssetType = 'Warehouse zone'
GROUP BY ALL;

-- Carrier scorecard per quarter (Q2): delivery lines from Phase 2 + transit readings from Phase 3.
CREATE OR REPLACE TABLE gold.agg_carrier_quarter AS
WITH delivery AS (
    SELECT d.YearQuarter, c.CarrierKey,
           COUNT(*)                            AS DeliveryLines,
           COUNT(*) FILTER (WHERE j.OTIFFlag)  AS OtifLines,
           SUM(f.FreightCostUSD)               AS FreightCostUSD,
           SUM(f.ShippedQuantityPacks)         AS ShippedPacks,
           AVG(f.TransitHours)                 AS AvgTransitHours
    FROM gold.fact_manufacturer_delivery AS f
    JOIN gold.dim_carrier AS c ON c.CarrierID = f.CarrierID
    JOIN gold.junk_shipment_profile AS j ON j.ShipmentProfileKey = f.ShipmentProfileKey
    JOIN gold.dim_date AS d ON d.DateKey = f.ActualDeliveryDateKey
    GROUP BY ALL
),
transit AS (
    SELECT d.YearQuarter, f.CarrierKey, SUM(f.ReadingCount) AS Readings, SUM(f.ShockEventCount) AS ShockEvents
    FROM gold.fact_thermal_exposure_hourly AS f
    JOIN gold.dim_date AS d ON d.DateKey = f.ExposureDateKey
    WHERE f.CarrierKey <> -1
    GROUP BY ALL
)
SELECT a.YearQuarter, c.CarrierName, c.TransportMode, a.DeliveryLines, a.OtifLines, a.FreightCostUSD,
       a.ShippedPacks, a.AvgTransitHours, COALESCE(t.Readings, 0) AS Readings, COALESCE(t.ShockEvents, 0) AS ShockEvents
FROM delivery AS a
JOIN gold.dim_carrier AS c ON c.CarrierKey = a.CarrierKey
LEFT JOIN transit AS t ON t.CarrierKey = a.CarrierKey AND t.YearQuarter = a.YearQuarter;

-- Lot exposure per warehouse x storage class (Q3).
CREATE OR REPLACE TABLE gold.agg_lot_trace_warehouse AS
SELECT w.WarehouseName, j.StorageClass,
       COUNT(*) AS Lots,
       COUNT(*) FILTER (WHERE j.ExposureStatus <> 'Not monitored')         AS MonitoredLots,
       COUNT(*) FILTER (WHERE j.ExposureStatus = 'Monitored - excursion')  AS LotsWithExcursion,
       COALESCE(SUM(f.ReceivedPacks) FILTER (WHERE j.ExposureStatus = 'Monitored - excursion'), 0) AS PacksInExcursionLots,
       COALESCE(SUM(f.SoldPacks) FILTER (WHERE j.ExposureStatus = 'Monitored - excursion'), 0)     AS PacksAlreadySold
FROM gold.fact_lot_trace AS f
JOIN gold.dim_warehouse AS w ON w.WarehouseKey = f.WarehouseKey
JOIN gold.junk_trace_status AS j ON j.TraceStatusKey = f.TraceStatusKey
GROUP BY ALL;
