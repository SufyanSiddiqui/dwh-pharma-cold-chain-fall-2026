-- Phase 2 pre-aggregated summary tables, rebuilt after every Gold load (same idea as 01_summary_tables.sql).

-- Stock positions per day x warehouse x disease category (Q1, dashboard 1).
-- A position is one warehouse x medicine on one day; all its lots share the same stock status.
CREATE OR REPLACE TABLE gold.agg_warehouse_daily_summary AS
WITH pos AS (
    SELECT f.SnapshotDateKey, f.WarehouseKey, f.MedicineKey, j.StockStatusFlag,
           SUM(f.ClosingQuantityPacks) AS ClosingPacks, MAX(f.DaysOfSupply) AS DaysOfSupply
    FROM gold.fact_warehouse_inventory AS f
    JOIN gold.junk_inventory_status AS j ON j.InventoryStatusKey = f.InventoryStatusKey
    GROUP BY f.SnapshotDateKey, f.WarehouseKey, f.MedicineKey, j.StockStatusFlag
)
SELECT
    p.SnapshotDateKey,
    w.WarehouseID,
    w.WarehouseName,
    l.Region,
    m.DiseaseCategory,
    COUNT(*)            AS Positions,
    SUM(p.ClosingPacks) AS ClosingPacks,
    COUNT(*) FILTER (WHERE p.StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk')) AS StockoutRiskPositions,
    COUNT(*) FILTER (WHERE p.StockStatusFlag = 'Overstock')                                AS OverstockPositions,
    ROUND(100.0 * COUNT(*) FILTER (WHERE p.StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk')) / COUNT(*), 2)
        AS StockoutRiskPct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE p.StockStatusFlag = 'Overstock') / COUNT(*), 2) AS OverstockPct,
    ROUND(AVG(p.DaysOfSupply), 1) AS AvgDaysOfSupply
FROM pos AS p
JOIN gold.dim_warehouse AS w ON w.WarehouseKey = p.WarehouseKey
JOIN gold.dim_location AS l ON l.LocationKey = w.LocationKey
JOIN gold.dim_medicine AS m ON m.MedicineKey = p.MedicineKey
GROUP BY p.SnapshotDateKey, w.WarehouseID, w.WarehouseName, l.Region, m.DiseaseCategory
ORDER BY p.SnapshotDateKey;

-- Packs and value by day x warehouse x cold chain x expiry bucket (Q2, dashboard 2).
-- Value uses the cost and price of the medicine version valid on the snapshot day.
CREATE OR REPLACE TABLE gold.agg_expiry_risk_matrix AS
SELECT
    f.SnapshotDateKey,
    w.WarehouseID,
    w.WarehouseName,
    m.ColdChainFlag,
    j.ExpiryRiskBucket,
    COUNT(DISTINCT f.WarehouseLotID)                                    AS LotCount,
    SUM(f.ClosingQuantityPacks)                                         AS AtRiskPacks,
    ROUND(SUM(f.ClosingQuantityPacks * m.UnitManufacturingCostUSD), 2)  AS AtRiskMfgCostUSD,
    ROUND(SUM(f.ClosingQuantityPacks * m.WholesalePriceUSD), 2)         AS AtRiskWholesaleValueUSD
FROM gold.fact_warehouse_inventory AS f
JOIN gold.dim_warehouse AS w ON w.WarehouseKey = f.WarehouseKey
JOIN gold.dim_medicine AS m ON m.MedicineKey = f.MedicineKey
JOIN gold.junk_inventory_status AS j ON j.InventoryStatusKey = f.InventoryStatusKey
GROUP BY f.SnapshotDateKey, w.WarehouseID, w.WarehouseName, m.ColdChainFlag, j.ExpiryRiskBucket
ORDER BY f.SnapshotDateKey;

-- FEFO, wastage and inbound OTIF by month x warehouse (Q3, dashboard 3).
-- Drill-across: the two facts are summed separately, then joined on the conformed month and warehouse.
CREATE OR REPLACE TABLE gold.agg_fefo_replenishment_month AS
WITH wh_fefo AS (
    SELECT d.YearMonth, w.WarehouseID, w.WarehouseName,
           SUM(f.ShippedQuantityPacks) AS ShippedPacks,
           ROUND(100.0 * SUM(CASE WHEN j.FEFOComplianceFlag THEN f.ShippedQuantityPacks ELSE 0 END)
                 / NULLIF(SUM(f.ShippedQuantityPacks), 0), 2) AS FEFOCompliancePct,
           SUM(f.ExpiredQuantityPacks + f.DamagedQuantityPacks) AS WastagePacks,
           ROUND(100.0 * SUM(f.ExpiredQuantityPacks + f.DamagedQuantityPacks)
                 / NULLIF(SUM(f.ShippedQuantityPacks + f.ExpiredQuantityPacks + f.DamagedQuantityPacks), 0), 2)
               AS WastageRatePct
    FROM gold.fact_warehouse_inventory AS f
    JOIN gold.dim_snapshot_date AS d ON d.SnapshotDateKey = f.SnapshotDateKey
    JOIN gold.dim_warehouse AS w ON w.WarehouseKey = f.WarehouseKey
    JOIN gold.junk_inventory_status AS j ON j.InventoryStatusKey = f.InventoryStatusKey
    GROUP BY d.YearMonth, w.WarehouseID, w.WarehouseName
),
delivery_otif AS (
    SELECT d.YearMonth, w.WarehouseID,
           COUNT(*) AS DeliveryLines,
           ROUND(100.0 * COUNT(*) FILTER (WHERE jp.OTIFFlag) / COUNT(*), 2) AS ReplenishmentOTIFPct
    FROM gold.fact_manufacturer_delivery AS fd
    JOIN gold.dim_delivery_date AS d ON d.DeliveryDateKey = fd.ActualDeliveryDateKey
    JOIN gold.dim_warehouse AS w ON w.WarehouseKey = fd.DestinationWarehouseKey
    JOIN gold.junk_shipment_profile AS jp ON jp.ShipmentProfileKey = fd.ShipmentProfileKey
    GROUP BY d.YearMonth, w.WarehouseID
)
SELECT wf.*, COALESCE(o.DeliveryLines, 0) AS DeliveryLines,
       o.ReplenishmentOTIFPct  -- NULL = no deliveries that month
FROM wh_fefo AS wf
LEFT JOIN delivery_otif AS o ON o.YearMonth = wf.YearMonth AND o.WarehouseID = wf.WarehouseID
ORDER BY wf.YearMonth, wf.WarehouseID;
