-- Q1 (summary table): same result as q1_zone_excursion_heatmap.sql, read from agg_excursion_month.
SELECT
    YearMonth,
    Region,
    WarehouseName,
    ZoneType,
    SUM(ValidReadings)  AS ValidReadings,
    SUM(BreachReadings) AS BreachReadings,
    ROUND(100.0 * SUM(BreachReadings) / NULLIF(SUM(ValidReadings), 0), 3) AS ExcursionRatePct,
    ROUND(SUM(OutOfRangeMinutes) / 60.0, 1) AS OutOfRangeHours,
    SUM(CriticalAlerts) AS CriticalAlerts
FROM gold.agg_excursion_month
GROUP BY YearMonth, Region, WarehouseName, ZoneType
ORDER BY YearMonth, Region, WarehouseName, ZoneType;
