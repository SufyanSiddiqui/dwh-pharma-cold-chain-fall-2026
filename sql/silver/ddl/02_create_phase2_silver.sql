-- Phase 2 Silver tables: Inventory, Expiry & Replenishment (02 manufacturing, 03 delivery, 04 warehouse).
-- The medicine master (incl. SafetyStockDays, lead time, review cycle) is already in silver.medicine.

-- Plants: ID from 02/03, name and GLN from 03 (SCD1, overwritten by the latest shipment)
CREATE TABLE IF NOT EXISTS silver_db.silver.plant (
    "PlantID"   VARCHAR PRIMARY KEY,
    "PlantGLN"  VARCHAR(13),
    "PlantName" VARCHAR
);

-- Warehouses: name, GLN and capacity from 04; city/state from 03 (04 has no location)
CREATE TABLE IF NOT EXISTS silver_db.silver.warehouse (
    "WarehouseID"                 VARCHAR PRIMARY KEY,
    "WarehouseGLN"                VARCHAR(13),
    "WarehouseName"               VARCHAR,
    "City"                        VARCHAR,
    "State"                       VARCHAR,
    "CountryCode"                 VARCHAR,
    "WarehouseTotalCapacityPacks" INTEGER
);

-- Junk rows: low-cardinality batch flags (02)
CREATE TABLE IF NOT EXISTS silver_db.silver.batch_quality (
    "BatchQualityHash"      VARCHAR PRIMARY KEY,
    "BatchStatus"           VARCHAR NOT NULL,
    "QualityTestStatus"     VARCHAR NOT NULL,
    "DeviationFlag"         BOOLEAN NOT NULL,
    "ManufacturingPriority" VARCHAR NOT NULL
);

-- Junk rows: low-cardinality shipment flags (03)
CREATE TABLE IF NOT EXISTS silver_db.silver.shipment_profile (
    "ShipmentProfileHash"      VARCHAR PRIMARY KEY,
    "TransportMode"            VARCHAR NOT NULL,
    "ColdChainRequiredFlag"    BOOLEAN NOT NULL,
    "OnTimeDeliveryFlag"       BOOLEAN NOT NULL,
    "InFullDeliveryFlag"       BOOLEAN NOT NULL,
    "OTIFFlag"                 BOOLEAN NOT NULL,
    "TemperatureExcursionFlag" BOOLEAN NOT NULL
);

-- One row per manufacturing order (accumulating snapshot: a later file can update the milestones)
CREATE TABLE IF NOT EXISTS silver_db.silver.manufacturing_batch (
    "ManufacturingOrderID"      VARCHAR PRIMARY KEY,
    "ProductionBatchID"         VARCHAR NOT NULL,
    "MedicineID"                VARCHAR NOT NULL,
    "PlantID"                   VARCHAR NOT NULL,
    "BatchQualityHash"          VARCHAR NOT NULL,
    "OrderDate"                 DATE,
    "PlannedStartDate"          DATE,
    "PlannedCompletionDate"     DATE,
    "ActualStartDate"           DATE,
    "ActualCompletionDate"      DATE NOT NULL,
    "QualitySampleDate"         DATE,
    "BatchReleaseDate"          DATE,
    "ExpiryDate"                DATE NOT NULL,
    "DemandSignalSource"        VARCHAR,
    "PlanningRunType"           VARCHAR,
    "DelayReason"               VARCHAR,
    "DeviationCategory"         VARCHAR,
    "PlannedQuantityPacks"      INTEGER NOT NULL,
    "ActualQuantityPacks"       INTEGER NOT NULL,
    "ReleasedQuantityPacks"     INTEGER NOT NULL,
    "RejectedQuantityPacks"     INTEGER NOT NULL,
    "YieldPct"                  DECIMAL(6,2),
    "SetupHours"                DECIMAL(8,2),
    "RunHours"                  DECIMAL(8,2),
    "DowntimeHours"             DECIMAL(8,2),
    "DelayDays"                 INTEGER,
    "LaborCostUSD"              DECIMAL(14,2),
    "MaterialCostUSD"           DECIMAL(14,2),
    "OverheadCostUSD"           DECIMAL(14,2),
    "TotalManufacturingCostUSD" DECIMAL(14,2) NOT NULL,
    "CostPerReleasedPackUSD"    DECIMAL(12,4),  -- empty when nothing was released
    "_source_ods_row_id"        BIGINT NOT NULL,
    "_source_batch_id"          VARCHAR NOT NULL,
    "_source_file"              VARCHAR NOT NULL,
    "_source_row_number"        BIGINT NOT NULL,
    "_source_ingested_at"       TIMESTAMPTZ NOT NULL
);

-- One row per shipment line from a plant to a regional warehouse
CREATE TABLE IF NOT EXISTS silver_db.silver.shipment_line (
    "ShipmentID"              VARCHAR NOT NULL,
    "ShipmentLineNumber"      INTEGER NOT NULL,
    "SSCC18"                  VARCHAR(18),
    "ManufacturingOrderID"    VARCHAR,
    "ProductionBatchID"       VARCHAR NOT NULL,
    "MedicineID"              VARCHAR NOT NULL,
    "OriginPlantID"           VARCHAR NOT NULL,
    "DestinationWarehouseID"  VARCHAR NOT NULL,
    "CarrierID"               VARCHAR,
    "CarrierName"             VARCHAR,
    "ShipmentProfileHash"     VARCHAR NOT NULL,
    "DispatchDate"            DATE NOT NULL,
    "PromisedDeliveryDate"    DATE,
    "ActualDeliveryDate"      DATE NOT NULL,
    "ShipmentStatus"          VARCHAR,
    "DeliveryExceptionReason" VARCHAR,
    "ShippedQuantityPacks"    INTEGER NOT NULL,
    "ReceivedQuantityPacks"   INTEGER NOT NULL,
    "DamagedQuantityPacks"    INTEGER NOT NULL,
    "ShortQuantityPacks"      INTEGER NOT NULL,
    "DistanceMiles"           DECIMAL(10,2),
    "TransitHours"            DECIMAL(8,2),
    "FreightCostUSD"          DECIMAL(12,2),
    "FreightCostPerPackUSD"   DECIMAL(12,4),
    "_source_ods_row_id"      BIGINT NOT NULL,
    "_source_batch_id"        VARCHAR NOT NULL,
    "_source_file"            VARCHAR NOT NULL,
    "_source_row_number"      BIGINT NOT NULL,
    "_source_ingested_at"     TIMESTAMPTZ NOT NULL,
    PRIMARY KEY ("ShipmentID", "ShipmentLineNumber")
);

-- One row per warehouse lot per snapshot day
CREATE TABLE IF NOT EXISTS silver_db.silver.warehouse_inventory (
    "InventorySnapshotID"       VARCHAR PRIMARY KEY,
    "SnapshotDate"              DATE NOT NULL,
    "WarehouseLotID"            VARCHAR NOT NULL,
    "InboundShipmentID"         VARCHAR NOT NULL,
    "InboundShipmentLineNumber" INTEGER NOT NULL,
    "ProductionBatchID"         VARCHAR NOT NULL,
    "MedicineID"                VARCHAR NOT NULL,
    "WarehouseID"               VARCHAR NOT NULL,
    "StorageZoneID"             VARCHAR,
    "StorageCondition"          VARCHAR,
    "BatchExpiryDate"           DATE NOT NULL,
    "DaysToExpiry"              INTEGER NOT NULL,
    "ExpiryRiskBucket"          VARCHAR NOT NULL,  -- derived from DaysToExpiry
    "InventoryStatus"           VARCHAR NOT NULL,
    "OpeningQuantityPacks"      INTEGER NOT NULL,
    "ReceivedQuantityPacks"     INTEGER NOT NULL,
    "PutawayQuantityPacks"      INTEGER NOT NULL,
    "QuarantineQuantityPacks"   INTEGER NOT NULL,
    "AvailableQuantityPacks"    INTEGER NOT NULL,
    "ReservedQuantityPacks"     INTEGER NOT NULL,
    "PickedQuantityPacks"       INTEGER NOT NULL,
    "ShippedQuantityPacks"      INTEGER NOT NULL,
    "TransferInQuantityPacks"   INTEGER NOT NULL,
    "TransferOutQuantityPacks"  INTEGER NOT NULL,
    "DamagedQuantityPacks"      INTEGER NOT NULL,
    "ExpiredQuantityPacks"      INTEGER NOT NULL,
    "AdjustmentQuantityPacks"   INTEGER NOT NULL,  -- can be negative
    "ClosingQuantityPacks"      INTEGER NOT NULL,
    "StockoutFlag"              BOOLEAN NOT NULL,
    "NearExpiryFlag"            BOOLEAN NOT NULL,
    "FEFOComplianceFlag"        BOOLEAN NOT NULL,
    "CycleCountPerformedFlag"   BOOLEAN,
    "CycleCountVariancePacks"   INTEGER,
    "DockToStockHours"          DECIMAL(8,2),
    "OrderPickingAccuracyPct"   DECIMAL(5,2),
    "AllocatedBinCapacityPacks" INTEGER,
    "WarehouseActivityStatus"   VARCHAR,
    "_source_ods_row_id"        BIGINT NOT NULL,
    "_source_batch_id"          VARCHAR NOT NULL,
    "_source_file"              VARCHAR NOT NULL,
    "_source_row_number"        BIGINT NOT NULL,
    "_source_ingested_at"       TIMESTAMPTZ NOT NULL
);

-- Derived: one row per warehouse x medicine x snapshot day ("position"), rebuilt after every 04 batch.
-- The source has no safety stock / reorder point / max stock, so they come from the medicine policy
-- (SafetyStockDays, ManufacturingLeadTimeDays, ReorderReviewCycleDays) and the 28-day average of shipped packs.
CREATE TABLE IF NOT EXISTS silver_db.silver.inventory_position (
    "WarehouseID"          VARCHAR NOT NULL,
    "MedicineID"           VARCHAR NOT NULL,
    "SnapshotDate"         DATE NOT NULL,
    "ClosingQuantityPacks" INTEGER NOT NULL,   -- all lots of the position
    "ShippedQuantityPacks" INTEGER NOT NULL,
    "AvgDailyDemandPacks"  DECIMAL(12,2) NOT NULL,
    "SafetyStockPacks"     INTEGER NOT NULL,
    "ReorderPointPacks"    INTEGER NOT NULL,
    "MaxStockPacks"        INTEGER NOT NULL,
    "DaysOfSupply"         DECIMAL(10,2),      -- empty when there was no demand
    "StockStatusFlag"      VARCHAR NOT NULL,   -- Stockout / Low Stock - Stockout Risk / Overstock / Normal
    PRIMARY KEY ("WarehouseID", "MedicineID", "SnapshotDate")
);
