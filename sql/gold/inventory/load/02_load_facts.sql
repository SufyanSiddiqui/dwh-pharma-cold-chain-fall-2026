-- Phase 2 incremental fact load: Silver -> Gold.
-- Inventory snapshots and delivery lines are appended (only rows not in Gold yet).
-- Manufacturing orders are an accumulating snapshot: a row is replaced when a newer file brings it again.
-- SCD2 lookup: the medicine version valid on the event date. Missing lookups go to -1; validation counts them.

INSERT INTO gold.fact_warehouse_inventory
WITH lots AS (
    -- the source has no receipt date: a lot's first snapshot is its "receive and putaway" day
    SELECT WarehouseLotID, MIN(SnapshotDate) AS ReceiptDate
    FROM silver_db.silver.warehouse_inventory
    GROUP BY WarehouseLotID
)
SELECT
    i.InventorySnapshotID,
    COALESCE(sd.DateKey, -1),
    COALESCE(rd.DateKey, -1),
    COALESCE(ed.DateKey, -1),
    COALESCE(w.WarehouseKey, -1),
    COALESCE(m.MedicineKey, -1),
    COALESCE(j.InventoryStatusKey, -1),
    i.WarehouseLotID,
    i.ProductionBatchID,
    i.InboundShipmentID,
    i.InboundShipmentLineNumber,
    i.OpeningQuantityPacks,
    i.ClosingQuantityPacks,
    i.AvailableQuantityPacks,
    i.ReservedQuantityPacks,
    i.QuarantineQuantityPacks,
    p.SafetyStockPacks,
    p.ReorderPointPacks,
    p.MaxStockPacks,
    i.ReceivedQuantityPacks,
    i.ShippedQuantityPacks,
    i.TransferInQuantityPacks,
    i.TransferOutQuantityPacks,
    i.DamagedQuantityPacks,
    i.ExpiredQuantityPacks,
    i.AdjustmentQuantityPacks,
    p.DaysOfSupply,
    i.DaysToExpiry,
    current_timestamp
FROM silver_db.silver.warehouse_inventory AS i
JOIN lots USING (WarehouseLotID)
LEFT JOIN silver_db.silver.inventory_position AS p USING (WarehouseID, MedicineID, SnapshotDate)
LEFT JOIN gold.dim_date AS sd ON sd.FullDate = i.SnapshotDate
LEFT JOIN gold.dim_date AS rd ON rd.FullDate = lots.ReceiptDate
LEFT JOIN gold.dim_date AS ed ON ed.FullDate = i.BatchExpiryDate
LEFT JOIN gold.dim_warehouse AS w ON w.WarehouseID = i.WarehouseID
LEFT JOIN gold.dim_medicine AS m
  ON m.MedicineID = i.MedicineID
 AND i.SnapshotDate BETWEEN m.EffectiveFromDate AND m.EffectiveToDate
LEFT JOIN gold.junk_inventory_status AS j
  ON j.InventoryStatusHash = inventory_status_hash(p.StockStatusFlag, i.ExpiryRiskBucket,
                                                   i.FEFOComplianceFlag, i.InventoryStatus)
WHERE NOT EXISTS (
    SELECT 1 FROM gold.fact_warehouse_inventory AS f WHERE f.InventorySnapshotID = i.InventorySnapshotID
)
ORDER BY COALESCE(sd.DateKey, -1);  -- date-ordered inserts let DuckDB zone maps skip row groups by date

INSERT OR REPLACE INTO gold.fact_manufacturing_batch
SELECT
    b.ManufacturingOrderID,
    b.ProductionBatchID,
    COALESCE(od.DateKey, -1),
    COALESCE(psd.DateKey, -1),
    COALESCE(pcd.DateKey, -1),
    COALESCE(asd.DateKey, -1),
    COALESCE(acd.DateKey, -1),
    COALESCE(qsd.DateKey, -1),
    COALESCE(brd.DateKey, -1),
    COALESCE(ed.DateKey, -1),
    COALESCE(m.MedicineKey, -1),
    COALESCE(pl.PlantKey, -1),
    COALESCE(j.BatchQualityKey, -1),
    b.PlannedQuantityPacks,
    b.ActualQuantityPacks,
    b.ReleasedQuantityPacks,
    b.RejectedQuantityPacks,
    b.LaborCostUSD,
    b.MaterialCostUSD,
    b.OverheadCostUSD,
    b.TotalManufacturingCostUSD,
    b.CostPerReleasedPackUSD,
    b.YieldPct,
    b.DelayDays,
    b._source_batch_id,
    current_timestamp
FROM silver_db.silver.manufacturing_batch AS b
LEFT JOIN gold.dim_date AS od  ON od.FullDate  = b.OrderDate
LEFT JOIN gold.dim_date AS psd ON psd.FullDate = b.PlannedStartDate
LEFT JOIN gold.dim_date AS pcd ON pcd.FullDate = b.PlannedCompletionDate
LEFT JOIN gold.dim_date AS asd ON asd.FullDate = b.ActualStartDate
LEFT JOIN gold.dim_date AS acd ON acd.FullDate = b.ActualCompletionDate
LEFT JOIN gold.dim_date AS qsd ON qsd.FullDate = b.QualitySampleDate
LEFT JOIN gold.dim_date AS brd ON brd.FullDate = b.BatchReleaseDate
LEFT JOIN gold.dim_date AS ed  ON ed.FullDate  = b.ExpiryDate
LEFT JOIN gold.dim_medicine AS m
  ON m.MedicineID = b.MedicineID
 AND b.ActualCompletionDate BETWEEN m.EffectiveFromDate AND m.EffectiveToDate
LEFT JOIN gold.dim_plant AS pl ON pl.PlantID = b.PlantID
LEFT JOIN gold.junk_batch_quality AS j ON j.BatchQualityHash = b.BatchQualityHash
WHERE NOT EXISTS (   -- new order, or Silver holds a newer version of it
    SELECT 1 FROM gold.fact_manufacturing_batch AS f
    WHERE f.ManufacturingOrderID = b.ManufacturingOrderID AND f._source_batch_id = b._source_batch_id
)
ORDER BY COALESCE(acd.DateKey, -1);

INSERT INTO gold.fact_manufacturer_delivery
SELECT
    s.ShipmentID,
    s.ShipmentLineNumber,
    s.ManufacturingOrderID,
    s.ProductionBatchID,
    s.CarrierID,
    s.SSCC18,
    COALESCE(dd.DateKey, -1),
    COALESCE(pd.DateKey, -1),
    COALESCE(ad.DateKey, -1),
    COALESCE(m.MedicineKey, -1),
    COALESCE(pl.PlantKey, -1),
    COALESCE(w.WarehouseKey, -1),
    COALESCE(j.ShipmentProfileKey, -1),
    s.ShippedQuantityPacks,
    s.ReceivedQuantityPacks,
    s.DamagedQuantityPacks,
    s.ShortQuantityPacks,
    s.FreightCostUSD,
    s.TransitHours,
    s.DistanceMiles,
    s.FreightCostPerPackUSD,
    current_timestamp
FROM silver_db.silver.shipment_line AS s
LEFT JOIN gold.dim_date AS dd ON dd.FullDate = s.DispatchDate
LEFT JOIN gold.dim_date AS pd ON pd.FullDate = s.PromisedDeliveryDate
LEFT JOIN gold.dim_date AS ad ON ad.FullDate = s.ActualDeliveryDate
LEFT JOIN gold.dim_medicine AS m
  ON m.MedicineID = s.MedicineID
 AND s.DispatchDate BETWEEN m.EffectiveFromDate AND m.EffectiveToDate
LEFT JOIN gold.dim_plant AS pl ON pl.PlantID = s.OriginPlantID
LEFT JOIN gold.dim_warehouse AS w ON w.WarehouseID = s.DestinationWarehouseID
LEFT JOIN gold.junk_shipment_profile AS j ON j.ShipmentProfileHash = s.ShipmentProfileHash
WHERE NOT EXISTS (
    SELECT 1 FROM gold.fact_manufacturer_delivery AS f
    WHERE f.ShipmentID = s.ShipmentID AND f.ShipmentLineNumber = s.ShipmentLineNumber
)
ORDER BY COALESCE(ad.DateKey, -1);
