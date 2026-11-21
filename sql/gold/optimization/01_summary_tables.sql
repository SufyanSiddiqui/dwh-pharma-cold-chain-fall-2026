-- Pre-aggregated summary tables (DuckDB has no materialized views, so these
-- tables play that role). They are rebuilt after every Gold load, which takes
-- about a second, and the dashboards query them instead of the 500k+ row facts.

-- Sales by month x medicine x channel group (serves the channel and fast/slow mover queries)
CREATE OR REPLACE TABLE gold.agg_sales_month AS
SELECT
    d.YearMonth,
    d.YearQuarter,
    d.MonthStartDate,
    m.MedicineID,
    ANY_VALUE(cm.GenericName)      AS GenericName,
    ANY_VALUE(cm.TherapeuticClass) AS TherapeuticClass,
    ANY_VALUE(cm.DiseaseCategory)  AS DiseaseCategory,
    ANY_VALUE(cm.ColdChainFlag)    AS ColdChainFlag,
    j.ChannelGroup,
    COUNT(*)                     AS Transactions,
    SUM(f.QuantitySoldPacks)     AS QuantitySoldPacks,
    SUM(f.GrossSalesAmountUSD)   AS GrossSalesAmountUSD,
    SUM(f.DiscountAmountUSD)     AS DiscountAmountUSD,
    SUM(f.NetSalesAmountUSD)     AS NetSalesAmountUSD,
    SUM(f.CostOfGoodsSoldUSD)    AS CostOfGoodsSoldUSD,
    SUM(f.GrossMarginUSD)        AS GrossMarginUSD,
    SUM(f.ReturnedQuantityPacks) AS ReturnedQuantityPacks
FROM gold.fact_sales AS f
JOIN gold.dim_date AS d ON d.DateKey = f.SalesDateKey
JOIN gold.dim_medicine AS m ON m.MedicineKey = f.MedicineKey
JOIN gold.dim_medicine AS cm ON cm.MedicineID = m.MedicineID AND cm.IsCurrent  -- current names
JOIN gold.junk_sales_profile AS j ON j.SalesProfileKey = f.SalesProfileKey
GROUP BY d.YearMonth, d.YearQuarter, d.MonthStartDate, m.MedicineID, j.ChannelGroup
ORDER BY d.YearMonth;

-- Hospital demand by month x hospital x disease category (serves the forecast vs actual query)
CREATE OR REPLACE TABLE gold.agg_demand_month AS
SELECT
    d.YearMonth,
    d.MonthStartDate,
    h.HospitalID,
    ANY_VALUE(ch.HospitalName) AS HospitalName,
    ANY_VALUE(l.Region)        AS Region,
    m.DiseaseCategory,
    COUNT(*)                        AS DemandRows,
    SUM(f.ForecastDemandPacks)      AS ForecastDemandPacks,
    SUM(f.RequestedQuantityPacks)   AS RequestedQuantityPacks,
    SUM(f.ReceivedQuantityPacks)    AS ReceivedQuantityPacks,
    SUM(f.ConsumedQuantityPacks)    AS ConsumedQuantityPacks,
    SUM(f.UnfulfilledDemandPacks)   AS UnfulfilledDemandPacks,
    SUM(f.UnfulfilledDemandPacks * m.WholesalePriceUSD) AS UnfulfilledDemandValueUSD,
    SUM(f.StockoutDays)             AS StockoutDays
FROM gold.fact_hospital_demand AS f
JOIN gold.dim_date AS d ON d.DateKey = f.DemandMonthKey
JOIN gold.dim_hospital AS h ON h.HospitalKey = f.HospitalKey
JOIN gold.dim_hospital AS ch ON ch.HospitalID = h.HospitalID AND ch.IsCurrent
JOIN gold.dim_location AS l ON l.LocationKey = ch.LocationKey
JOIN gold.dim_medicine AS m ON m.MedicineKey = f.MedicineKey
GROUP BY d.YearMonth, d.MonthStartDate, h.HospitalID, m.DiseaseCategory
ORDER BY d.YearMonth;
