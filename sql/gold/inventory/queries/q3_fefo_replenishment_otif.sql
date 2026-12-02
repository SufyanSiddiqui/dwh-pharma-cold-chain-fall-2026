WITH wh_fefo AS (
  SELECT d.YearMonth, w.WarehouseID, w.WarehouseName,
         SUM(f.ShippedQuantityPacks) AS ShippedPacks,
         ROUND(100.0 * SUM(CASE WHEN j.FEFOComplianceFlag THEN f.ShippedQuantityPacks ELSE 0 END)
               / NULLIF(SUM(f.ShippedQuantityPacks), 0), 2) AS FEFOCompliancePct,
         SUM(f.ExpiredQuantityPacks + f.DamagedQuantityPacks) AS WastagePacks
  FROM gold.fact_warehouse_inventory f
  JOIN gold.dim_snapshot_date d ON d.SnapshotDateKey = f.SnapshotDateKey
  JOIN gold.dim_warehouse w ON w.WarehouseKey = f.WarehouseKey
  JOIN gold.junk_inventory_status j ON j.InventoryStatusKey = f.InventoryStatusKey
  GROUP BY d.YearMonth, w.WarehouseID, w.WarehouseName
), delivery_otif AS (
  SELECT d.YearMonth, w.WarehouseID,
         ROUND(100.0 * COUNT(*) FILTER (WHERE jp.OTIFFlag) / COUNT(*), 2) AS ReplenishmentOTIFPct
  FROM gold.fact_manufacturer_delivery fd
  JOIN gold.dim_delivery_date d ON d.DeliveryDateKey = fd.ActualDeliveryDateKey
  JOIN gold.dim_warehouse w ON w.WarehouseKey = fd.DestinationWarehouseKey
  JOIN gold.junk_shipment_profile jp ON jp.ShipmentProfileKey = fd.ShipmentProfileKey
  GROUP BY d.YearMonth, w.WarehouseID
)
SELECT wf.*, o.ReplenishmentOTIFPct  -- NULL = no deliveries that month
FROM wh_fefo wf
LEFT JOIN delivery_otif o ON o.YearMonth = wf.YearMonth AND o.WarehouseID = wf.WarehouseID
ORDER BY wf.YearMonth, wf.WarehouseID;
