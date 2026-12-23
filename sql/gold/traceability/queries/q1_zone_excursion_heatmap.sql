-- Q1 (base): Temperature and humidity excursions in the warehouse zones,
-- by month, warehouse and zone type (the heatmap). Star join on the hourly exposure fact.
SELECT
    d.YearMonth,
    l.Region,
    w.WarehouseName,
    z.ZoneType,
    SUM(f.ValidReadingCount)  AS ValidReadings,
    SUM(f.BreachReadingCount) AS BreachReadings,
    ROUND(100.0 * SUM(f.BreachReadingCount) / NULLIF(SUM(f.ValidReadingCount), 0), 3) AS ExcursionRatePct,
    ROUND(SUM(f.OutOfRangeMinutes) / 60.0, 1) AS OutOfRangeHours,
    SUM(f.CriticalAlertCount) AS CriticalAlerts
FROM gold.fact_thermal_exposure_hourly AS f
JOIN gold.dim_date         AS d ON d.DateKey = f.ExposureDateKey
JOIN gold.dim_warehouse    AS w ON w.WarehouseKey = f.WarehouseKey
JOIN gold.dim_location     AS l ON l.LocationKey = w.LocationKey
JOIN gold.dim_storage_zone AS z ON z.StorageZoneKey = f.StorageZoneKey
JOIN gold.dim_device       AS v ON v.DeviceKey = f.DeviceKey
WHERE v.AssetType = 'Warehouse zone'
GROUP BY d.YearMonth, l.Region, w.WarehouseName, z.ZoneType
ORDER BY d.YearMonth, l.Region, w.WarehouseName, z.ZoneType;
