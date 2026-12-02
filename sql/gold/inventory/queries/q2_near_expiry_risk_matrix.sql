WITH latest AS (SELECT MAX(SnapshotDateKey) AS k FROM gold.fact_warehouse_inventory)
SELECT w.WarehouseID, w.WarehouseName, m.ColdChainFlag, j.ExpiryRiskBucket,
       COUNT(DISTINCT f.WarehouseLotID) AS LotCount,
       SUM(f.ClosingQuantityPacks) AS AtRiskPacks,
       ROUND(SUM(f.ClosingQuantityPacks * m.UnitManufacturingCostUSD), 2) AS AtRiskMfgCostUSD,
       ROUND(SUM(f.ClosingQuantityPacks * m.WholesalePriceUSD), 2) AS AtRiskWholesaleValueUSD
FROM gold.fact_warehouse_inventory f
JOIN latest ON f.SnapshotDateKey = latest.k
JOIN gold.dim_warehouse w ON w.WarehouseKey = f.WarehouseKey
JOIN gold.dim_medicine m ON m.MedicineKey = f.MedicineKey
JOIN gold.junk_inventory_status j ON j.InventoryStatusKey = f.InventoryStatusKey
GROUP BY w.WarehouseID, w.WarehouseName, m.ColdChainFlag, j.ExpiryRiskBucket
ORDER BY w.WarehouseID, m.ColdChainFlag DESC, j.ExpiryRiskBucket;
