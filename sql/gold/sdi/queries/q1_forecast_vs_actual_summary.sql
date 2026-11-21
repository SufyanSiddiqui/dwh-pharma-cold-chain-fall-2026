-- Q1 (summary table): same result as q1_forecast_vs_actual.sql, read from agg_demand_month.
SELECT
    YearMonth,
    Region,
    DiseaseCategory,
    SUM(ForecastDemandPacks)   AS ForecastPacks,
    SUM(ConsumedQuantityPacks) AS ConsumedPacks,
    ROUND(SUM(ConsumedQuantityPacks) / NULLIF(SUM(ForecastDemandPacks), 0), 3) AS ForecastToConsumptionRatio,
    ROUND(100.0 * SUM(ReceivedQuantityPacks) / NULLIF(SUM(RequestedQuantityPacks), 0), 2) AS DemandFulfillmentPct,
    SUM(UnfulfilledDemandPacks) AS UnfulfilledPacks,
    ROUND(SUM(UnfulfilledDemandValueUSD), 2) AS UnfulfilledDemandValueUSD
FROM gold.agg_demand_month
GROUP BY YearMonth, Region, DiseaseCategory
ORDER BY YearMonth, Region, DiseaseCategory;
