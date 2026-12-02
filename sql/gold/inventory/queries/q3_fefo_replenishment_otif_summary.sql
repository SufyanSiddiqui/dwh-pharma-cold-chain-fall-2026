SELECT YearMonth, WarehouseID, WarehouseName, ShippedPacks, FEFOCompliancePct, WastagePacks, ReplenishmentOTIFPct
FROM gold.agg_fefo_replenishment_month ORDER BY YearMonth, WarehouseID;
