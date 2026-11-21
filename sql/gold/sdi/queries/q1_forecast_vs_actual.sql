-- Q1 (base): Hospital forecast vs actual consumption and unfulfilled demand,
-- by month, region and disease category. Star join on the demand fact.
SELECT
    dm.YearMonth,
    l.Region,
    m.DiseaseCategory,
    SUM(f.ForecastDemandPacks)   AS ForecastPacks,
    SUM(f.ConsumedQuantityPacks) AS ConsumedPacks,
    ROUND(SUM(f.ConsumedQuantityPacks) / NULLIF(SUM(f.ForecastDemandPacks), 0), 3) AS ForecastToConsumptionRatio,
    ROUND(100.0 * SUM(f.ReceivedQuantityPacks) / NULLIF(SUM(f.RequestedQuantityPacks), 0), 2) AS DemandFulfillmentPct,
    SUM(f.UnfulfilledDemandPacks) AS UnfulfilledPacks,
    ROUND(SUM(f.UnfulfilledDemandPacks * m.WholesalePriceUSD), 2) AS UnfulfilledDemandValueUSD
FROM gold.fact_hospital_demand AS f
JOIN gold.dim_demand_month AS dm ON dm.DemandMonthKey = f.DemandMonthKey
JOIN gold.dim_medicine AS m ON m.MedicineKey = f.MedicineKey
JOIN gold.dim_hospital AS h ON h.HospitalKey = f.HospitalKey
JOIN gold.dim_location AS l ON l.LocationKey = h.LocationKey
GROUP BY dm.YearMonth, l.Region, m.DiseaseCategory
ORDER BY dm.YearMonth, l.Region, m.DiseaseCategory;
