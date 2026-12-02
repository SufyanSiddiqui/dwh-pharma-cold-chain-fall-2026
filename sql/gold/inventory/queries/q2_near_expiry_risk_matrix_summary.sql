SELECT WarehouseID, WarehouseName, ColdChainFlag, ExpiryRiskBucket, LotCount, AtRiskPacks, AtRiskMfgCostUSD, AtRiskWholesaleValueUSD
FROM gold.agg_expiry_risk_matrix
WHERE SnapshotDateKey = (SELECT MAX(SnapshotDateKey) FROM gold.agg_expiry_risk_matrix)
ORDER BY WarehouseID, ColdChainFlag DESC, ExpiryRiskBucket;
