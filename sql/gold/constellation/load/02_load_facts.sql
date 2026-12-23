-- fact_inventory_position: one row per snapshot day x warehouse x medicine, built from the three marts.
--   stock, expiry and outbound demand  <- fact_warehouse_inventory (Phase 2)
--   lead time                          <- dim_medicine + fact_manufacturing_batch + fact_manufacturer_delivery (Phase 2)
--   cold-chain exposure                <- fact_lot_trace + junk_trace_status (Phase 3)
--   demand trend and hospital pressure <- fact_sales + fact_hospital_demand (Phase 1), per medicine
-- The 05 sales are a sample of outbound, so they set the trend (a ratio), not the level of demand.
-- Refresh: the last 30 loaded days and every newer snapshot day are deleted and rebuilt, so late inventory
-- rows and new excursions are picked up. An empty table is built from the first snapshot.
-- A warehouse x medicine with no stock and no outbound in 90 days is not a position and gets no row.

CREATE OR REPLACE TEMP TABLE pos_days AS
SELECT d.DateKey AS SnapshotDateKey, d.FullDate
FROM (SELECT DISTINCT SnapshotDateKey FROM gold.main.fact_warehouse_inventory) AS s
JOIN gold.main.dim_date AS d ON d.DateKey = s.SnapshotDateKey
WHERE d.FullDate > COALESCE((SELECT MAX(dd.FullDate) FROM gold.main.fact_inventory_position AS p
                             JOIN gold.main.dim_date AS dd ON dd.DateKey = p.SnapshotDateKey) - INTERVAL 30 DAY,
                            DATE '1900-01-01');

-- 90 days before the first day to rebuild, so the trailing demand is complete
CREATE OR REPLACE TEMP TABLE inv AS
SELECT i.SnapshotDateKey, d.FullDate, i.WarehouseKey, m.MedicineID, i.WarehouseLotID, i.DaysToExpiry,
       i.ClosingQuantityPacks, i.AvailableQuantityPacks, i.ShippedQuantityPacks, i.ReceivedQuantityPacks,
       m.MinimumRemainingShelfLifeDays
FROM gold.main.fact_warehouse_inventory AS i
JOIN gold.main.dim_date AS d ON d.DateKey = i.SnapshotDateKey
JOIN gold.main.dim_medicine AS m ON m.MedicineKey = i.MedicineKey
WHERE d.FullDate > (SELECT MIN(FullDate) FROM pos_days) - INTERVAL 90 DAY;

CREATE OR REPLACE TEMP TABLE exposed_lots AS
SELECT t.WarehouseLotID
FROM gold.main.fact_lot_trace AS t
JOIN gold.main.junk_trace_status AS j ON j.TraceStatusKey = t.TraceStatusKey
WHERE j.ExposureStatus = 'Monitored - excursion';

-- Phase 1: pharmacy sales trend per medicine and snapshot day (all warehouses, so every sale counts):
-- daily sales of the last 30 days / daily sales of the 60 days before, kept between 0.8 and 1.25;
-- 1.0 when the 60 days hold fewer than 30 packs. Pharmacies sell after the warehouse has shipped,
-- so the trend is taken per medicine, not per warehouse position.
CREATE OR REPLACE TEMP TABLE sales_trend AS
WITH sold AS (
    SELECT m.MedicineID, d.FullDate, SUM(s.QuantitySoldPacks) AS SoldPacks
    FROM gold.main.fact_sales AS s
    JOIN gold.main.dim_medicine AS m ON m.MedicineKey = s.MedicineKey
    JOIN gold.main.dim_date AS d ON d.DateKey = s.SalesDateKey
    GROUP BY ALL
),
days AS (
    SELECT DISTINCT m.MedicineID, d.FullDate
    FROM gold.main.dim_medicine AS m
    CROSS JOIN (SELECT FullDate FROM gold.main.dim_date
                WHERE DateKey IN (SELECT DISTINCT SnapshotDateKey FROM gold.main.fact_warehouse_inventory)) AS d
    WHERE m.MedicineKey <> -1
),
win AS (
    SELECT x.MedicineID, x.FullDate,
           SUM(x.SoldPacks) OVER (PARTITION BY x.MedicineID ORDER BY x.FullDate RANGE BETWEEN INTERVAL 29 DAY PRECEDING AND CURRENT ROW) AS Sold30,
           SUM(x.SoldPacks) OVER (PARTITION BY x.MedicineID ORDER BY x.FullDate RANGE BETWEEN INTERVAL 89 DAY PRECEDING AND CURRENT ROW) AS Sold90,
           x.IsSnapshot
    FROM (SELECT MedicineID, FullDate, SoldPacks, 0 AS IsSnapshot FROM sold
          UNION ALL SELECT MedicineID, FullDate, 0, 1 FROM days) AS x
)
SELECT MedicineID, FullDate,
       CASE WHEN MAX(Sold90 - Sold30) >= 30
            THEN LEAST(1.25, GREATEST(0.8, (MAX(Sold30) / 30.0) / (MAX(Sold90 - Sold30) / 60.0))) ELSE 1.0 END AS SalesTrendIndex
FROM win
WHERE IsSnapshot = 1
GROUP BY ALL;

-- Phase 1: hospital demand per medicine and month (all hospitals); used the month after it ends
CREATE OR REPLACE TEMP TABLE hospital_month AS
SELECT m.MedicineID, d.MonthStartDate, SUM(h.UnfulfilledDemandPacks) AS UnfulfilledPacks
FROM gold.main.fact_hospital_demand AS h
JOIN gold.main.dim_medicine AS m ON m.MedicineKey = h.MedicineKey
JOIN gold.main.dim_date AS d ON d.DateKey = h.DemandMonthKey
GROUP BY ALL;

-- every warehouse x medicine from its first snapshot onwards, so days without stock show as stockouts
CREATE OR REPLACE TEMP TABLE grid AS
WITH first_seen AS (
    SELECT i.WarehouseKey, m.MedicineID, MIN(i.SnapshotDateKey) AS FirstDateKey
    FROM gold.main.fact_warehouse_inventory AS i
    JOIN gold.main.dim_medicine AS m ON m.MedicineKey = i.MedicineKey
    WHERE i.WarehouseKey <> -1
    GROUP BY ALL
),
all_days AS (
    SELECT d.DateKey AS SnapshotDateKey, d.FullDate
    FROM (SELECT DISTINCT SnapshotDateKey FROM inv) AS s
    JOIN gold.main.dim_date AS d ON d.DateKey = s.SnapshotDateKey
)
SELECT a.SnapshotDateKey, a.FullDate, f.WarehouseKey, f.MedicineID
FROM all_days AS a
JOIN first_seen AS f ON a.SnapshotDateKey >= f.FirstDateKey;

CREATE OR REPLACE TEMP TABLE daily AS
SELECT g.SnapshotDateKey, g.FullDate, g.WarehouseKey, g.MedicineID,
       COALESCE(SUM(i.ClosingQuantityPacks), 0)   AS ClosingPacks,
       COALESCE(SUM(i.AvailableQuantityPacks), 0) AS AvailablePacks,
       COALESCE(SUM(i.ShippedQuantityPacks), 0)   AS ShippedPacks,
       COALESCE(SUM(i.ReceivedQuantityPacks), 0)  AS ReceivedPacks,
       COALESCE(SUM(i.ClosingQuantityPacks) FILTER (WHERE i.DaysToExpiry <= 90), 0) AS NearExpiryPacks,
       COALESCE(SUM(i.ClosingQuantityPacks) FILTER (WHERE i.DaysToExpiry < i.MinimumRemainingShelfLifeDays), 0) AS ShortShelfLifePacks,
       COALESCE(SUM(i.ClosingQuantityPacks) FILTER (WHERE i.WarehouseLotID IN (SELECT WarehouseLotID FROM exposed_lots)), 0) AS ColdChainExposedPacks
FROM grid AS g
LEFT JOIN inv AS i
       ON i.SnapshotDateKey = g.SnapshotDateKey AND i.WarehouseKey = g.WarehouseKey AND i.MedicineID = g.MedicineID
GROUP BY ALL;


-- lead time known on each day: nominal days + average manufacturing delay and transit so far (ASOF on the date)
CREATE OR REPLACE TEMP TABLE delay_hist AS
SELECT m.MedicineID, d.FullDate,
       AVG(b.DelayDays) OVER (PARTITION BY m.MedicineID ORDER BY d.FullDate ROWS UNBOUNDED PRECEDING) AS AvgDelayDays
FROM gold.main.fact_manufacturing_batch AS b
JOIN gold.main.dim_medicine AS m ON m.MedicineKey = b.MedicineKey
JOIN gold.main.dim_date AS d ON d.DateKey = b.BatchReleaseDateKey;

CREATE OR REPLACE TEMP TABLE transit_hist AS
SELECT m.MedicineID, d.FullDate,
       AVG(f.TransitHours) OVER (PARTITION BY m.MedicineID ORDER BY d.FullDate ROWS UNBOUNDED PRECEDING) / 24.0 AS AvgTransitDays
FROM gold.main.fact_manufacturer_delivery AS f
JOIN gold.main.dim_medicine AS m ON m.MedicineKey = f.MedicineKey
JOIN gold.main.dim_date AS d ON d.DateKey = f.ActualDeliveryDateKey;

CREATE OR REPLACE TEMP TABLE calc AS
WITH windows AS (
    SELECT *, SUM(ShippedPacks) OVER (PARTITION BY WarehouseKey, MedicineID ORDER BY FullDate
                                      RANGE BETWEEN INTERVAL 89 DAY PRECEDING AND CURRENT ROW) / 90.0 AS AvgDailyDemandPacks
    FROM daily
),
demand AS (
    SELECT w.*, COALESCE(t.SalesTrendIndex, 1.0) AS SalesTrendIndex, COALESCE(h.UnfulfilledPacks, 0) AS HospitalUnfulfilledPacks
    FROM windows AS w
    LEFT JOIN sales_trend AS t ON t.MedicineID = w.MedicineID AND t.FullDate = w.FullDate
    LEFT JOIN hospital_month AS h
           ON h.MedicineID = w.MedicineID AND h.MonthStartDate = date_trunc('month', w.FullDate) - INTERVAL 1 MONTH
),
withlt AS (
    SELECT dm.*, m.MedicineKey, m.SafetyStockDays, m.ReorderReviewCycleDays, m.UnitManufacturingCostUSD,
           m.ManufacturingLeadTimeDays + COALESCE(dl.AvgDelayDays, 0) + COALESCE(tr.AvgTransitDays, 0) AS LeadTimeDays
    FROM demand AS dm
    JOIN gold.main.dim_medicine AS m
      ON m.MedicineID = dm.MedicineID AND dm.FullDate >= m.EffectiveFromDate AND dm.FullDate < COALESCE(m.EffectiveToDate, DATE '9999-12-31')
    ASOF LEFT JOIN delay_hist AS dl ON dl.MedicineID = dm.MedicineID AND dm.FullDate >= dl.FullDate
    ASOF LEFT JOIN transit_hist AS tr ON tr.MedicineID = dm.MedicineID AND dm.FullDate >= tr.FullDate
    WHERE dm.SnapshotDateKey IN (SELECT SnapshotDateKey FROM pos_days)
),
forecast AS (
    SELECT *, AvgDailyDemandPacks * SalesTrendIndex AS ForecastDailyDemandPacks,
           CASE WHEN HospitalUnfulfilledPacks > 0 THEN 1 ELSE 0 END AS HospitalPressureFlag
    FROM withlt
),
sized AS (
    -- safety stock and reorder point use the forecast; hospital pressure adds 25% safety stock (our assumption)
    SELECT *,
           ROUND(ForecastDailyDemandPacks * SafetyStockDays * CASE WHEN HospitalPressureFlag = 1 THEN 1.25 ELSE 1 END) AS SafetyStockPacks,
           ClosingPacks / NULLIF(AvgDailyDemandPacks, 0) AS DaysOfSupply
    FROM forecast
),
sized2 AS (
    SELECT *, SafetyStockPacks + ROUND(ForecastDailyDemandPacks * LeadTimeDays) AS ReorderPointPacks FROM sized
),
banded AS (
    SELECT *,
           CASE WHEN AvgDailyDemandPacks = 0 THEN 'No demand'
                WHEN ClosingPacks = 0 THEN 'Stockout'
                WHEN ClosingPacks < SafetyStockPacks THEN 'Below safety stock'
                WHEN ClosingPacks < ReorderPointPacks THEN 'Below reorder point'
                WHEN DaysOfSupply > 180 THEN 'Over 180 days'
                ELSE 'Healthy' END AS StockBand
    FROM sized2
)
SELECT *,
       CASE WHEN ColdChainExposedPacks > 0 THEN 'Hold: cold-chain check'
            WHEN ShortShelfLifePacks > 0 THEN 'Write-off risk'
            WHEN StockBand IN ('Stockout', 'Below safety stock', 'Below reorder point')
                 AND MAX(CASE WHEN StockBand = 'Over 180 days' THEN 1 ELSE 0 END)
                     OVER (PARTITION BY SnapshotDateKey, MedicineID) = 1 THEN 'Transfer in'
            WHEN StockBand IN ('Stockout', 'Below safety stock', 'Below reorder point') THEN 'Order'
            WHEN StockBand = 'Over 180 days' OR (StockBand = 'No demand' AND ClosingPacks > 0) THEN 'Excess'
            ELSE 'OK' END AS Action
FROM banded;

DELETE FROM gold.main.fact_inventory_position WHERE SnapshotDateKey IN (SELECT SnapshotDateKey FROM pos_days);

INSERT INTO gold.main.fact_inventory_position
    (SnapshotDateKey, WarehouseKey, MedicineKey, ReplenishmentActionKey, ClosingPacks, AvailablePacks, ShippedPacks,
     ReceivedPacks, AvgDailyDemandPacks, SalesTrendIndex, ForecastDailyDemandPacks,
     HospitalUnfulfilledPacks, HospitalPressureFlag, DaysOfSupply, LeadTimeDays, SafetyStockPacks, ReorderPointPacks,
     RecommendedOrderPacks, NearExpiryPacks, ShortShelfLifePacks, ColdChainExposedPacks, StockValueUSD, AtRiskValueUSD)
SELECT c.SnapshotDateKey, c.WarehouseKey, c.MedicineKey, COALESCE(j.ReplenishmentActionKey, -1),
       c.ClosingPacks, c.AvailablePacks, c.ShippedPacks, c.ReceivedPacks,
       ROUND(c.AvgDailyDemandPacks, 2), ROUND(c.SalesTrendIndex, 3), ROUND(c.ForecastDailyDemandPacks, 2),
       c.HospitalUnfulfilledPacks, c.HospitalPressureFlag, ROUND(c.DaysOfSupply, 1), ROUND(c.LeadTimeDays, 1),
       c.SafetyStockPacks, c.ReorderPointPacks,
       CASE WHEN c.Action IN ('Order', 'Transfer in')
            THEN GREATEST(0, ROUND(c.ReorderPointPacks + c.ForecastDailyDemandPacks * c.ReorderReviewCycleDays - c.ClosingPacks))
            ELSE 0 END,
       c.NearExpiryPacks, c.ShortShelfLifePacks, c.ColdChainExposedPacks,
       ROUND(c.ClosingPacks * c.UnitManufacturingCostUSD, 2),
       ROUND(LEAST(c.ClosingPacks, c.ShortShelfLifePacks + c.ColdChainExposedPacks) * c.UnitManufacturingCostUSD, 2)
FROM calc AS c
LEFT JOIN gold.main.junk_replenishment_action AS j ON j.Action = c.Action AND j.StockBand = c.StockBand
WHERE c.ClosingPacks > 0 OR c.AvgDailyDemandPacks > 0;
