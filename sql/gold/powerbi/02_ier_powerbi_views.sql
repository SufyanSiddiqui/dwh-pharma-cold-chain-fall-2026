-- Phase 2 (IER) Power BI views: the Gold star schema as Power BI sees it.
-- 2 facts + 5 dimensions, joined in the model by 8 relationships, so every slicer
-- (date, region, warehouse, disease category, storage type) filters every visual.
-- The report is generated: python3 scripts/design/build_ier_pbip.py -> bi/powerbi/ier_pbip.
--
--   ier_inventory         fact: one row per warehouse lot per snapshot day
--   ier_deliveries        fact: one row per plant-to-warehouse shipment line
--   ier_date              dim: the days covered by the two facts
--   ier_warehouse         dim: warehouse with city, state and region
--   ier_medicine          dim: medicine version (SCD2) with class, category and storage type
--   ier_stock_status      junk dim: stock status, expiry bucket, FEFO flag of a lot
--   ier_shipment_profile  junk dim: transport mode and OTIF flags of a delivery line
--
-- Views read the live Gold tables, so they never go stale. Re-created after every Gold load
-- (phase2_gold_ier.refresh_summary_tables). Only text, whole numbers, doubles and dates are
-- exposed: the DuckDB ODBC driver hands DECIMAL and BOOLEAN to Power BI as text.

CREATE SCHEMA IF NOT EXISTS gold.powerbi;

-- the one-table-per-visual design this replaces
DROP TABLE IF EXISTS gold.powerbi.ier_kpi_cards;
DROP TABLE IF EXISTS gold.powerbi.ier_stock_status_by_warehouse;
DROP TABLE IF EXISTS gold.powerbi.ier_expiry_value_by_warehouse;
DROP TABLE IF EXISTS gold.powerbi.ier_action_list;

-- ---------------------------------------------------------------- facts
CREATE OR REPLACE VIEW gold.powerbi.ier_inventory AS
SELECT
    f.SnapshotDateKey,
    f.WarehouseKey,
    f.MedicineKey,
    f.InventoryStatusKey,
    f.WarehouseLotID,
    d.FullDate                                         AS SnapshotDate,
    f.ClosingQuantityPacks                             AS ClosingPacks,
    f.ShippedQuantityPacks                             AS ShippedPacks,
    f.ExpiredQuantityPacks + f.DamagedQuantityPacks    AS WastagePacks,
    -- valued at the manufacturing cost of the medicine version valid that day
    CAST(f.ClosingQuantityPacks * m.UnitManufacturingCostUSD AS DOUBLE) AS StockValueUSD,
    CAST((f.ExpiredQuantityPacks + f.DamagedQuantityPacks) * m.UnitManufacturingCostUSD AS DOUBLE) AS WastageValueUSD
FROM gold.main.fact_warehouse_inventory AS f
JOIN gold.main.dim_date AS d ON d.DateKey = f.SnapshotDateKey
JOIN gold.main.dim_medicine AS m ON m.MedicineKey = f.MedicineKey;

CREATE OR REPLACE VIEW gold.powerbi.ier_deliveries AS
SELECT
    ActualDeliveryDateKey   AS DeliveryDateKey,
    DestinationWarehouseKey AS WarehouseKey,
    MedicineKey,
    ShipmentProfileKey,
    ShippedQuantityPacks    AS ShippedPacks,
    ReceivedQuantityPacks   AS ReceivedPacks
FROM gold.main.fact_manufacturer_delivery;

-- ---------------------------------------------------------------- dimensions
CREATE OR REPLACE VIEW gold.powerbi.ier_date AS
WITH used AS (
    SELECT SnapshotDateKey AS DateKey FROM gold.main.fact_warehouse_inventory
    UNION ALL
    SELECT ActualDeliveryDateKey FROM gold.main.fact_manufacturer_delivery
)
SELECT DateKey, FullDate, MonthStartDate, YearMonth,
       CAST(MonthNum AS INTEGER) AS MonthNum, MonthName, CAST(Year AS INTEGER) AS Year
FROM gold.main.dim_date
WHERE DateKey BETWEEN (SELECT MIN(DateKey) FROM used WHERE DateKey > 0)
                  AND (SELECT MAX(DateKey) FROM used);

CREATE OR REPLACE VIEW gold.powerbi.ier_warehouse AS
SELECT w.WarehouseKey,
       w.WarehouseName                 AS Warehouse,
       COALESCE(l.City, 'Unknown')     AS City,
       COALESCE(l.State, 'Unknown')    AS State,
       COALESCE(l.Region, 'Unknown')   AS Region
FROM gold.main.dim_warehouse AS w
LEFT JOIN gold.main.dim_location AS l ON l.LocationKey = w.LocationKey
WHERE w.WarehouseKey > 0;

CREATE OR REPLACE VIEW gold.powerbi.ier_medicine AS
SELECT MedicineKey,
       GenericName       AS Medicine,
       TherapeuticClass,
       DiseaseCategory,
       CASE WHEN ColdChainFlag THEN 'Cold chain' ELSE 'Ambient' END AS StorageType
FROM gold.main.dim_medicine
WHERE MedicineKey > 0;

CREATE OR REPLACE VIEW gold.powerbi.ier_stock_status AS
SELECT InventoryStatusKey,
       StockStatusFlag  AS StockStatus,
       ExpiryRiskBucket AS ExpiryBucket,
       CASE ExpiryRiskBucket WHEN 'Expired' THEN 1 WHEN '<=30 Days Critical' THEN 2
                             WHEN '31-60 Days Warning' THEN 3 WHEN '61-90 Days Watch' THEN 4
                             WHEN '>90 Days Safe' THEN 5 ELSE 6 END AS ExpiryBucketSort,
       CASE WHEN FEFOComplianceFlag THEN 'Yes' ELSE 'No' END AS FEFOCompliant,
       InventoryStatus
FROM gold.main.junk_inventory_status;

CREATE OR REPLACE VIEW gold.powerbi.ier_shipment_profile AS
SELECT ShipmentProfileKey,
       TransportMode,
       CASE WHEN OnTimeDeliveryFlag THEN 'Yes' ELSE 'No' END AS OnTime,
       CASE WHEN InFullDeliveryFlag THEN 'Yes' ELSE 'No' END AS InFull,
       CASE WHEN OTIFFlag THEN 'Yes' ELSE 'No' END           AS OTIF
FROM gold.main.junk_shipment_profile;
