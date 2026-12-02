WITH latest AS (SELECT MAX(SnapshotDateKey) AS k FROM gold.fact_warehouse_inventory),
pos AS (  -- one row per warehouse x medicine position on the latest day
  SELECT f.WarehouseKey, f.MedicineKey, j.StockStatusFlag,
         SUM(f.ClosingQuantityPacks) AS ClosingPacks, MAX(f.DaysOfSupply) AS DaysOfSupply
  FROM gold.fact_warehouse_inventory f
  JOIN latest ON f.SnapshotDateKey = latest.k
  JOIN gold.junk_inventory_status j ON j.InventoryStatusKey = f.InventoryStatusKey
  GROUP BY f.WarehouseKey, f.MedicineKey, j.StockStatusFlag
)
SELECT w.WarehouseID, w.WarehouseName, l.Region, m.DiseaseCategory,
       COUNT(*) AS Positions,
       SUM(p.ClosingPacks) AS ClosingPacks,
       COUNT(*) FILTER (WHERE p.StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk')) AS StockoutRiskPositions,
       COUNT(*) FILTER (WHERE p.StockStatusFlag = 'Overstock') AS OverstockPositions,
       ROUND(100.0 * COUNT(*) FILTER (WHERE p.StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk')) / COUNT(*), 2) AS StockoutRiskPct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE p.StockStatusFlag = 'Overstock') / COUNT(*), 2) AS OverstockPct,
       ROUND(AVG(p.DaysOfSupply), 1) AS AvgDaysOfSupply
FROM pos p
JOIN gold.dim_warehouse w ON w.WarehouseKey = p.WarehouseKey
JOIN gold.dim_location l ON l.LocationKey = w.LocationKey
JOIN gold.dim_medicine m ON m.MedicineKey = p.MedicineKey
GROUP BY w.WarehouseID, w.WarehouseName, l.Region, m.DiseaseCategory
ORDER BY w.WarehouseID, m.DiseaseCategory;
