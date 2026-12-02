SELECT WarehouseID, WarehouseName, Region, DiseaseCategory, Positions, ClosingPacks,
       StockoutRiskPositions, OverstockPositions, StockoutRiskPct, OverstockPct, AvgDaysOfSupply
FROM gold.agg_warehouse_daily_summary
WHERE SnapshotDateKey = (SELECT MAX(SnapshotDateKey) FROM gold.agg_warehouse_daily_summary)
ORDER BY WarehouseID, DiseaseCategory;
