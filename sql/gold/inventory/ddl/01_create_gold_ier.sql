-- Phase 2 Inventory, Expiry & Replenishment (IER) tables in gold.duckdb.
-- Runs after the Phase 1 DDL: dim_date, dim_location and dim_medicine are shared (conformed).
-- Key -1 is the "Unknown / Not applicable" member of every dimension.

-- ---------------------------------------------------------------- dim_medicine: Phase 2 columns (all SCD1)
-- Not part of the SCD2 hash, so the Phase 1 versions do not change.
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS InternalSKU VARCHAR;
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS StorageMinTempC DECIMAL(6,2);
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS StorageMaxTempC DECIMAL(6,2);
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS MaxHumidityPct DECIMAL(6,2);
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS ShelfLifeMonths SMALLINT;
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS MinimumRemainingShelfLifeDays INTEGER;
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS PrimarySupplierID VARCHAR;
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS PrimaryPlantID VARCHAR;
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS ManufacturingLeadTimeDays INTEGER;
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS StandardBatchSizePacks INTEGER;
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS SafetyStockDays INTEGER;
ALTER TABLE gold.dim_medicine ADD COLUMN IF NOT EXISTS ReorderReviewCycleDays INTEGER;

-- ---------------------------------------------------------------- dimensions
-- SCD1: name, GLN and capacity from 04; location from 03
CREATE TABLE IF NOT EXISTS gold.dim_warehouse (
    WarehouseKey                INTEGER PRIMARY KEY,
    WarehouseID                 VARCHAR UNIQUE,
    WarehouseName               VARCHAR,
    WarehouseGLN                VARCHAR,
    LocationKey                 INTEGER,
    WarehouseTotalCapacityPacks INTEGER
);

-- SCD1: the source has only ID, name and GLN for plants
CREATE TABLE IF NOT EXISTS gold.dim_plant (
    PlantKey  INTEGER PRIMARY KEY,
    PlantID   VARCHAR UNIQUE,
    PlantName VARCHAR,
    PlantGLN  VARCHAR
);

-- Junk dimension: daily status of a lot (max 4 x 5 x 2 x 5 = 200 rows)
CREATE TABLE IF NOT EXISTS gold.junk_inventory_status (
    InventoryStatusKey  INTEGER PRIMARY KEY,
    InventoryStatusHash VARCHAR UNIQUE,
    StockStatusFlag     VARCHAR,   -- position level: Stockout / Low Stock - Stockout Risk / Overstock / Normal
    ExpiryRiskBucket    VARCHAR,
    FEFOComplianceFlag  BOOLEAN,
    InventoryStatus     VARCHAR
);

-- Junk dimension: flags of a manufacturing batch (02)
CREATE TABLE IF NOT EXISTS gold.junk_batch_quality (
    BatchQualityKey       INTEGER PRIMARY KEY,
    BatchQualityHash      VARCHAR UNIQUE,
    BatchStatus           VARCHAR,
    QualityTestStatus     VARCHAR,
    DeviationFlag         BOOLEAN,
    ManufacturingPriority VARCHAR
);

-- Junk dimension: flags of a shipment line (03)
CREATE TABLE IF NOT EXISTS gold.junk_shipment_profile (
    ShipmentProfileKey       INTEGER PRIMARY KEY,
    ShipmentProfileHash      VARCHAR UNIQUE,
    TransportMode            VARCHAR,
    ColdChainRequiredFlag    BOOLEAN,
    OnTimeDeliveryFlag       BOOLEAN,
    InFullDeliveryFlag       BOOLEAN,
    OTIFFlag                 BOOLEAN,
    TemperatureExcursionFlag BOOLEAN
);

-- ---------------------------------------------------------------- facts
-- Periodic snapshot fact: one row per warehouse lot per snapshot day
CREATE TABLE IF NOT EXISTS gold.fact_warehouse_inventory (
    InventorySnapshotID       VARCHAR PRIMARY KEY,
    SnapshotDateKey           INTEGER NOT NULL,  -- role: snapshot date
    LotReceiptDateKey         INTEGER NOT NULL,  -- role: lot receipt date (first snapshot of the lot)
    ExpiryDateKey             INTEGER NOT NULL,  -- role: batch expiry date
    WarehouseKey              INTEGER NOT NULL,
    MedicineKey               INTEGER NOT NULL,
    InventoryStatusKey        INTEGER NOT NULL,
    WarehouseLotID            VARCHAR,           -- degenerate
    ProductionBatchID         VARCHAR,           -- degenerate: links to fact_manufacturing_batch
    InboundShipmentID         VARCHAR,           -- degenerate: links to fact_manufacturer_delivery
    InboundShipmentLineNumber INTEGER,           -- degenerate
    OpeningQuantityPacks      INTEGER,           -- semi-additive
    ClosingQuantityPacks      INTEGER,           -- semi-additive
    AvailableQuantityPacks    INTEGER,           -- semi-additive
    ReservedQuantityPacks     INTEGER,           -- semi-additive
    QuarantineQuantityPacks   INTEGER,           -- semi-additive
    SafetyStockPacks          INTEGER,           -- non-additive (position level, use MAX)
    ReorderPointPacks         INTEGER,           -- non-additive (position level, use MAX)
    MaxStockPacks             INTEGER,           -- non-additive (position level, use MAX)
    ReceivedQuantityPacks     INTEGER,
    ShippedQuantityPacks      INTEGER,
    TransferInQuantityPacks   INTEGER,
    TransferOutQuantityPacks  INTEGER,
    DamagedQuantityPacks      INTEGER,
    ExpiredQuantityPacks      INTEGER,
    AdjustmentQuantityPacks   INTEGER,           -- can be negative
    DaysOfSupply              DECIMAL(10,2),     -- non-additive (position level)
    DaysToExpiry              INTEGER,           -- non-additive
    _loaded_at                TIMESTAMPTZ,
    UNIQUE (SnapshotDateKey, WarehouseLotID)
);

-- Accumulating snapshot fact: one row per manufacturing order, replaced when a later file updates it.
-- ProductionBatchID is unique too, but DuckDB's INSERT OR REPLACE allows only one unique key,
-- so that is checked in validation instead of by a constraint.
CREATE TABLE IF NOT EXISTS gold.fact_manufacturing_batch (
    ManufacturingOrderID      VARCHAR PRIMARY KEY,
    ProductionBatchID         VARCHAR,           -- degenerate
    OrderDateKey              INTEGER NOT NULL,
    PlannedStartDateKey       INTEGER NOT NULL,
    PlannedCompletionDateKey  INTEGER NOT NULL,
    ActualStartDateKey        INTEGER NOT NULL,
    ActualCompletionDateKey   INTEGER NOT NULL,  -- role: production date
    QualitySampleDateKey      INTEGER NOT NULL,
    BatchReleaseDateKey       INTEGER NOT NULL,
    ExpiryDateKey             INTEGER NOT NULL,  -- role: expiry date
    MedicineKey               INTEGER NOT NULL,
    PlantKey                  INTEGER NOT NULL,
    BatchQualityKey           INTEGER NOT NULL,
    PlannedQuantityPacks      INTEGER,
    ActualQuantityPacks       INTEGER,
    ReleasedQuantityPacks     INTEGER,
    RejectedQuantityPacks     INTEGER,
    LaborCostUSD              DECIMAL(14,2),
    MaterialCostUSD           DECIMAL(14,2),
    OverheadCostUSD           DECIMAL(14,2),
    TotalManufacturingCostUSD DECIMAL(14,2),
    CostPerReleasedPackUSD    DECIMAL(12,4),     -- non-additive
    YieldPct                  DECIMAL(6,2),      -- non-additive
    DelayDays                 INTEGER,           -- non-additive
    _source_batch_id          VARCHAR,           -- the file version this row came from
    _loaded_at                TIMESTAMPTZ
);

-- Transaction fact: one row per shipment line from a plant to a regional warehouse
CREATE TABLE IF NOT EXISTS gold.fact_manufacturer_delivery (
    ShipmentID              VARCHAR NOT NULL,
    ShipmentLineNumber      INTEGER NOT NULL,
    ManufacturingOrderID    VARCHAR,             -- degenerate
    ProductionBatchID       VARCHAR,             -- degenerate
    CarrierID               VARCHAR,             -- degenerate
    SSCC18                  VARCHAR,             -- degenerate
    DispatchDateKey         INTEGER NOT NULL,    -- role: dispatch date
    PromisedDeliveryDateKey INTEGER NOT NULL,
    ActualDeliveryDateKey   INTEGER NOT NULL,    -- role: delivery date
    MedicineKey             INTEGER NOT NULL,
    OriginPlantKey          INTEGER NOT NULL,
    DestinationWarehouseKey INTEGER NOT NULL,
    ShipmentProfileKey      INTEGER NOT NULL,
    ShippedQuantityPacks    INTEGER,
    ReceivedQuantityPacks   INTEGER,
    DamagedQuantityPacks    INTEGER,
    ShortQuantityPacks      INTEGER,
    FreightCostUSD          DECIMAL(12,2),
    TransitHours            DECIMAL(8,2),        -- non-additive
    DistanceMiles           DECIMAL(10,2),       -- non-additive
    FreightCostPerPackUSD   DECIMAL(12,4),       -- non-additive
    _loaded_at              TIMESTAMPTZ,
    PRIMARY KEY (ShipmentID, ShipmentLineNumber)
);

-- ---------------------------------------------------------------- role-playing date views
-- dim_expiry_date and dim_delivery_date come from Phase 1 and are reused.
CREATE OR REPLACE VIEW gold.dim_snapshot_date AS
    SELECT DateKey AS SnapshotDateKey, FullDate AS SnapshotFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

CREATE OR REPLACE VIEW gold.dim_lot_receipt_date AS
    SELECT DateKey AS LotReceiptDateKey, FullDate AS LotReceiptFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

CREATE OR REPLACE VIEW gold.dim_production_date AS
    SELECT DateKey AS ProductionDateKey, FullDate AS ProductionFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

CREATE OR REPLACE VIEW gold.dim_dispatch_date AS
    SELECT DateKey AS DispatchDateKey, FullDate AS DispatchFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

-- The junk key of a lot row; used by both the dimension and the fact load
CREATE OR REPLACE TEMP MACRO inventory_status_hash(stock_status, expiry_bucket, fefo, inventory_status) AS
    md5(concat_ws(chr(31), COALESCE(stock_status, '~'), expiry_bucket, CAST(fefo AS VARCHAR), inventory_status));
