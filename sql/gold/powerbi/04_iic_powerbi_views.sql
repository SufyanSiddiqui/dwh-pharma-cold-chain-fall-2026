-- Phase 4 (IIC) Power BI views: 2 facts + 3 conformed dimensions, 5 relationships.
--
--   iic_position      fact: one row per day x warehouse x medicine (fact_inventory_position), action and band flattened
--   iic_demand_month  fact: drill-across by month x medicine: outbound (Phase 2), pharmacy sales and hospital
--                     forecast (Phase 1). Each fact is summed on its own first, so none multiplies another.
--   iic_date          dim: the days covered by the position fact
--   iic_warehouse     dim: warehouse with city, state and region
--   iic_medicine      dim: every SCD2 version of the medicine (key-level), with its disease category
--
-- The demand view has no warehouse (sales and hospital demand are not kept per warehouse), so the
-- Warehouse and Region slicers do not filter it. Only text, whole numbers, doubles and dates are exposed.

CREATE SCHEMA IF NOT EXISTS gold.powerbi;

-- ---------------------------------------------------------------- facts
CREATE OR REPLACE VIEW gold.powerbi.iic_position AS
SELECT
    p.SnapshotDateKey                         AS DateKey,
    p.WarehouseKey,
    p.MedicineKey,
    j.Action,
    CAST(j.ActionPriority AS INTEGER)         AS ActionPriority,
    j.StockBand,
    CASE WHEN p.HospitalPressureFlag = 1 THEN 'Yes' ELSE 'No' END AS HospitalPressure,
    p.ClosingPacks,
    p.AvailablePacks,
    p.ShippedPacks,
    p.ReceivedPacks,
    CAST(p.AvgDailyDemandPacks AS DOUBLE)      AS AvgDailyDemandPacks,
    CAST(p.SalesTrendIndex AS DOUBLE)          AS SalesTrendIndex,
    CAST(p.ForecastDailyDemandPacks AS DOUBLE) AS ForecastDailyDemandPacks,
    p.HospitalUnfulfilledPacks,
    CAST(p.DaysOfSupply AS DOUBLE)             AS DaysOfSupply,
    CAST(p.LeadTimeDays AS DOUBLE)             AS LeadTimeDays,
    p.SafetyStockPacks,
    p.ReorderPointPacks,
    p.RecommendedOrderPacks,
    p.NearExpiryPacks,
    p.ShortShelfLifePacks,
    p.ColdChainExposedPacks,
    CAST(p.StockValueUSD AS DOUBLE)            AS StockValueUSD,
    CAST(p.AtRiskValueUSD AS DOUBLE)           AS AtRiskValueUSD,
    CAST(CASE WHEN j.Action = 'Excess' THEN p.StockValueUSD ELSE 0 END AS DOUBLE) AS ExcessValueUSD,
    CAST(CASE WHEN p.AvgDailyDemandPacks > 0 THEN 1 ELSE 0 END AS INTEGER) AS HasDemand,
    CAST(CASE WHEN j.StockBand IN ('Stockout', 'Below safety stock', 'Below reorder point') THEN 1 ELSE 0 END AS INTEGER) AS BelowReorderPoint
FROM gold.main.fact_inventory_position AS p
JOIN gold.main.junk_replenishment_action AS j ON j.ReplenishmentActionKey = p.ReplenishmentActionKey;

CREATE OR REPLACE VIEW gold.powerbi.iic_demand_month AS
WITH outbound AS (
    SELECT d.MonthStartDate, p.MedicineKey, SUM(p.ShippedPacks) AS OutboundPacks
    FROM gold.main.fact_inventory_position AS p
    JOIN gold.main.dim_date AS d ON d.DateKey = p.SnapshotDateKey
    GROUP BY ALL
),
sales AS (
    SELECT d.MonthStartDate, s.MedicineKey, SUM(s.QuantitySoldPacks) AS PharmacySoldPacks
    FROM gold.main.fact_sales AS s
    JOIN gold.main.dim_date AS d ON d.DateKey = s.SalesDateKey
    GROUP BY ALL
),
forecast AS (
    SELECT d.MonthStartDate, h.MedicineKey, SUM(h.ForecastDemandPacks) AS HospitalForecastPacks,
           SUM(h.UnfulfilledDemandPacks) AS HospitalUnfulfilledPacks
    FROM gold.main.fact_hospital_demand AS h
    JOIN gold.main.dim_date AS d ON d.DateKey = h.DemandMonthKey
    GROUP BY ALL
),
joined AS (
    SELECT COALESCE(o.MonthStartDate, s.MonthStartDate, f.MonthStartDate) AS MonthStartDate,
           COALESCE(o.MedicineKey, s.MedicineKey, f.MedicineKey)          AS MedicineKey,
           COALESCE(o.OutboundPacks, 0)            AS OutboundPacks,
           COALESCE(s.PharmacySoldPacks, 0)        AS PharmacySoldPacks,
           COALESCE(f.HospitalForecastPacks, 0)    AS HospitalForecastPacks,
           COALESCE(f.HospitalUnfulfilledPacks, 0) AS HospitalUnfulfilledPacks
    FROM outbound AS o
    FULL JOIN sales AS s USING (MonthStartDate, MedicineKey)
    FULL JOIN forecast AS f USING (MonthStartDate, MedicineKey)
)
-- only the months the position fact covers, so the date slicer and the chart line up
SELECT d.DateKey, j.MedicineKey,
       CAST(j.OutboundPacks AS BIGINT)            AS OutboundPacks,
       CAST(j.PharmacySoldPacks AS BIGINT)        AS PharmacySoldPacks,
       CAST(j.HospitalForecastPacks AS BIGINT)    AS HospitalForecastPacks,
       CAST(j.HospitalUnfulfilledPacks AS BIGINT) AS HospitalUnfulfilledPacks
FROM joined AS j
JOIN gold.main.dim_date AS d ON d.FullDate = j.MonthStartDate
WHERE d.DateKey BETWEEN (SELECT MIN(SnapshotDateKey) // 100 * 100 + 1 FROM gold.main.fact_inventory_position)
                    AND (SELECT MAX(SnapshotDateKey) FROM gold.main.fact_inventory_position);

-- ---------------------------------------------------------------- dimensions
CREATE OR REPLACE VIEW gold.powerbi.iic_date AS
SELECT DateKey, FullDate, MonthStartDate, YearMonth, YearQuarter,
       CAST(MonthNum AS INTEGER) AS MonthNum, MonthName, CAST(Year AS INTEGER) AS Year,
       CASE WHEN FullDate = last_day(FullDate) THEN 'Yes' ELSE 'No' END AS IsMonthEnd
FROM gold.main.dim_date
WHERE DateKey BETWEEN (SELECT MIN(SnapshotDateKey) // 100 * 100 + 1 FROM gold.main.fact_inventory_position)
                  AND (SELECT MAX(SnapshotDateKey) FROM gold.main.fact_inventory_position);

CREATE OR REPLACE VIEW gold.powerbi.iic_warehouse AS
SELECT w.WarehouseKey,
       w.WarehouseName                 AS Warehouse,
       COALESCE(l.City, 'Unknown')     AS City,
       COALESCE(l.State, 'Unknown')    AS State,
       COALESCE(l.Region, 'Unknown')   AS Region
FROM gold.main.dim_warehouse AS w
LEFT JOIN gold.main.dim_location AS l ON l.LocationKey = w.LocationKey
WHERE w.WarehouseKey > 0;

CREATE OR REPLACE VIEW gold.powerbi.iic_medicine AS
SELECT MedicineKey,
       GenericName       AS Medicine,
       TherapeuticClass,
       DiseaseCategory,
       CASE WHEN ColdChainFlag THEN 'Cold chain' ELSE 'Ambient' END AS StorageType,
       CAST(SafetyStockDays AS INTEGER)        AS SafetyStockDays,
       CAST(ReorderReviewCycleDays AS INTEGER) AS ReorderReviewCycleDays
FROM gold.main.dim_medicine
WHERE MedicineKey > 0;
