-- Phase 2 incremental dimension load: Silver -> Gold.
-- Runs after the Phase 1 dimension load, so dim_date, dim_location (incl. the warehouse
-- cities from 03) and the dim_medicine versions are already in place.
-- New surrogate key = current max key + row number; existing keys never change.

-- ---------------------------------------------------------------- unknown members (-1)
INSERT OR IGNORE INTO gold.dim_warehouse (WarehouseKey, WarehouseID, WarehouseName, LocationKey)
VALUES (-1, 'UNKNOWN', 'Unknown', -1);
INSERT OR IGNORE INTO gold.dim_plant (PlantKey, PlantID, PlantName)
VALUES (-1, 'UNKNOWN', 'Unknown');
INSERT OR IGNORE INTO gold.junk_inventory_status (InventoryStatusKey, InventoryStatusHash, StockStatusFlag,
                                                  ExpiryRiskBucket, InventoryStatus)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', 'Unknown');
INSERT OR IGNORE INTO gold.junk_batch_quality (BatchQualityKey, BatchQualityHash, BatchStatus, QualityTestStatus,
                                               ManufacturingPriority)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', 'Unknown');
INSERT OR IGNORE INTO gold.junk_shipment_profile (ShipmentProfileKey, ShipmentProfileHash, TransportMode)
VALUES (-1, 'UNKNOWN', 'Unknown');

-- ---------------------------------------------------------------- dim_medicine: Phase 2 columns (SCD1)
UPDATE gold.dim_medicine AS g
SET InternalSKU = s.InternalSKU, StorageMinTempC = s.StorageMinTempC, StorageMaxTempC = s.StorageMaxTempC,
    MaxHumidityPct = s.MaxHumidityPct, ShelfLifeMonths = s.ShelfLifeMonths,
    MinimumRemainingShelfLifeDays = s.MinimumRemainingShelfLifeDays,
    PrimarySupplierID = s.PrimarySupplierID, PrimaryPlantID = s.PrimaryPlantID,
    ManufacturingLeadTimeDays = s.ManufacturingLeadTimeDays, StandardBatchSizePacks = s.StandardBatchSizePacks,
    SafetyStockDays = s.SafetyStockDays, ReorderReviewCycleDays = s.ReorderReviewCycleDays
FROM (
    SELECT * FROM silver_db.silver.medicine
    QUALIFY ROW_NUMBER() OVER (PARTITION BY MedicineID ORDER BY EffectiveFromDate DESC) = 1
) AS s
WHERE g.MedicineID = s.MedicineID;

-- ---------------------------------------------------------------- dim_warehouse (SCD1)
INSERT INTO gold.dim_warehouse (WarehouseKey, WarehouseID)
SELECT
    (SELECT COALESCE(MAX(WarehouseKey), 0) FROM gold.dim_warehouse WHERE WarehouseKey > 0)
        + ROW_NUMBER() OVER (ORDER BY s.WarehouseID),
    s.WarehouseID
FROM silver_db.silver.warehouse AS s
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_warehouse AS g WHERE g.WarehouseID = s.WarehouseID);

UPDATE gold.dim_warehouse AS g
SET WarehouseName = s.WarehouseName,
    WarehouseGLN  = s.WarehouseGLN,
    LocationKey   = COALESCE(l.LocationKey, -1),
    WarehouseTotalCapacityPacks = s.WarehouseTotalCapacityPacks
FROM silver_db.silver.warehouse AS s
LEFT JOIN gold.dim_location AS l
  ON l.City = s.City AND l.State = s.State AND l.CountryCode = s.CountryCode
WHERE g.WarehouseID = s.WarehouseID;

-- ---------------------------------------------------------------- dim_plant (SCD1)
INSERT INTO gold.dim_plant (PlantKey, PlantID)
SELECT
    (SELECT COALESCE(MAX(PlantKey), 0) FROM gold.dim_plant WHERE PlantKey > 0)
        + ROW_NUMBER() OVER (ORDER BY s.PlantID),
    s.PlantID
FROM silver_db.silver.plant AS s
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_plant AS g WHERE g.PlantID = s.PlantID);

UPDATE gold.dim_plant AS g
SET PlantName = s.PlantName, PlantGLN = s.PlantGLN
FROM silver_db.silver.plant AS s
WHERE g.PlantID = s.PlantID;

-- ---------------------------------------------------------------- junk dimensions
-- Inventory status combines the lot's own flags with the stock status of its position
INSERT INTO gold.junk_inventory_status
SELECT
    (SELECT COALESCE(MAX(InventoryStatusKey), 0) FROM gold.junk_inventory_status WHERE InventoryStatusKey > 0)
        + ROW_NUMBER() OVER (ORDER BY hash),
    hash, StockStatusFlag, ExpiryRiskBucket, FEFOComplianceFlag, InventoryStatus
FROM (
    SELECT DISTINCT
        inventory_status_hash(p.StockStatusFlag, i.ExpiryRiskBucket, i.FEFOComplianceFlag, i.InventoryStatus) AS hash,
        p.StockStatusFlag, i.ExpiryRiskBucket, i.FEFOComplianceFlag, i.InventoryStatus
    FROM silver_db.silver.warehouse_inventory AS i
    LEFT JOIN silver_db.silver.inventory_position AS p USING (WarehouseID, MedicineID, SnapshotDate)
) AS s
WHERE NOT EXISTS (SELECT 1 FROM gold.junk_inventory_status AS g WHERE g.InventoryStatusHash = s.hash);

INSERT INTO gold.junk_batch_quality
SELECT
    (SELECT COALESCE(MAX(BatchQualityKey), 0) FROM gold.junk_batch_quality WHERE BatchQualityKey > 0)
        + ROW_NUMBER() OVER (ORDER BY s.BatchQualityHash),
    s.BatchQualityHash, s.BatchStatus, s.QualityTestStatus, s.DeviationFlag, s.ManufacturingPriority
FROM silver_db.silver.batch_quality AS s
WHERE NOT EXISTS (SELECT 1 FROM gold.junk_batch_quality AS g WHERE g.BatchQualityHash = s.BatchQualityHash);

INSERT INTO gold.junk_shipment_profile
SELECT
    (SELECT COALESCE(MAX(ShipmentProfileKey), 0) FROM gold.junk_shipment_profile WHERE ShipmentProfileKey > 0)
        + ROW_NUMBER() OVER (ORDER BY s.ShipmentProfileHash),
    s.ShipmentProfileHash, s.TransportMode, s.ColdChainRequiredFlag, s.OnTimeDeliveryFlag,
    s.InFullDeliveryFlag, s.OTIFFlag, s.TemperatureExcursionFlag
FROM silver_db.silver.shipment_profile AS s
WHERE NOT EXISTS (SELECT 1 FROM gold.junk_shipment_profile AS g WHERE g.ShipmentProfileHash = s.ShipmentProfileHash);
