-- 04_warehouse_data: one row per warehouse lot per snapshot day.
CREATE OR REPLACE TEMP TABLE inventory_assessed AS
WITH parsed AS (
    SELECT
        *,
        NULLIF(TRIM("InventorySnapshotID"), '') AS snapshot_id,
        TRY_CAST(NULLIF(TRIM("SnapshotDate"), '') AS DATE) AS snapshot_date,
        NULLIF(TRIM("WarehouseLotID"), '') AS lot_id,
        NULLIF(TRIM("InboundShipmentID"), '') AS shipment_id,
        TRY_CAST(NULLIF(TRIM("InboundShipmentLineNumber"), '') AS INTEGER) AS shipment_line_number,
        NULLIF(TRIM("ProductionBatchID"), '') AS batch_id,
        NULLIF(TRIM("MedicineID"), '') AS medicine_id,
        NULLIF(TRIM("WarehouseID"), '') AS warehouse_id,
        NULLIF(TRIM("WarehouseGLN"), '') AS warehouse_gln,
        NULLIF(TRIM("WarehouseName"), '') AS warehouse_name,
        TRY_CAST(NULLIF(TRIM("WarehouseTotalCapacityPacks"), '') AS INTEGER) AS warehouse_capacity,
        NULLIF(TRIM("StorageZoneID"), '') AS storage_zone_id,
        NULLIF(TRIM("StorageCondition"), '') AS storage_condition,
        TRY_CAST(NULLIF(TRIM("BatchExpiryDate"), '') AS DATE) AS expiry_date,
        TRY_CAST(NULLIF(TRIM("DaysToExpiry"), '') AS INTEGER) AS days_to_expiry,
        NULLIF(TRIM("InventoryStatus"), '') AS inventory_status,
        NULLIF(TRIM("WarehouseActivityStatus"), '') AS activity_status,
        TRY_CAST(NULLIF(TRIM("OpeningQuantityPacks"), '') AS INTEGER) AS opening_qty,
        TRY_CAST(NULLIF(TRIM("ReceivedQuantityPacks"), '') AS INTEGER) AS received_qty,
        TRY_CAST(NULLIF(TRIM("PutawayQuantityPacks"), '') AS INTEGER) AS putaway_qty,
        TRY_CAST(NULLIF(TRIM("QuarantineQuantityPacks"), '') AS INTEGER) AS quarantine_qty,
        TRY_CAST(NULLIF(TRIM("AvailableQuantityPacks"), '') AS INTEGER) AS available_qty,
        TRY_CAST(NULLIF(TRIM("ReservedQuantityPacks"), '') AS INTEGER) AS reserved_qty,
        TRY_CAST(NULLIF(TRIM("PickedQuantityPacks"), '') AS INTEGER) AS picked_qty,
        TRY_CAST(NULLIF(TRIM("ShippedQuantityPacks"), '') AS INTEGER) AS shipped_qty,
        TRY_CAST(NULLIF(TRIM("TransferInQuantityPacks"), '') AS INTEGER) AS transfer_in_qty,
        TRY_CAST(NULLIF(TRIM("TransferOutQuantityPacks"), '') AS INTEGER) AS transfer_out_qty,
        TRY_CAST(NULLIF(TRIM("DamagedQuantityPacks"), '') AS INTEGER) AS damaged_qty,
        TRY_CAST(NULLIF(TRIM("ExpiredQuantityPacks"), '') AS INTEGER) AS expired_qty,
        TRY_CAST(NULLIF(TRIM("AdjustmentQuantityPacks"), '') AS INTEGER) AS adjustment_qty,
        TRY_CAST(NULLIF(TRIM("ClosingQuantityPacks"), '') AS INTEGER) AS closing_qty,
        TRY_CAST(NULLIF(TRIM("CycleCountVariancePacks"), '') AS INTEGER) AS cycle_count_variance,
        TRY_CAST(NULLIF(TRIM("DockToStockHours"), '') AS DECIMAL(8,2)) AS dock_to_stock_hours,
        TRY_CAST(NULLIF(TRIM("OrderPickingAccuracyPct"), '') AS DECIMAL(5,2)) AS picking_accuracy_pct,
        TRY_CAST(NULLIF(TRIM("AllocatedBinCapacityPacks"), '') AS INTEGER) AS bin_capacity,
        CASE UPPER(NULLIF(TRIM("StockoutFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS stockout_flag,
        CASE UPPER(NULLIF(TRIM("NearExpiryFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS near_expiry_flag,
        CASE UPPER(NULLIF(TRIM("FEFOComplianceFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS fefo_flag,
        CASE UPPER(NULLIF(TRIM("CycleCountPerformedFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS cycle_count_flag
    FROM bronze_source.bronze.warehouse_inventory
    WHERE "_source_batch_id" = getvariable('source_batch_id')
       -- retry rows that were only waiting for their medicine / batch / shipment to be loaded
       OR "_source_ods_row_id" IN (
           SELECT held.source_ods_row_id
           FROM silver_db.silver.quarantine_rows AS held
           WHERE held.source_table = 'ods.warehouse_inventory'
             AND regexp_full_match(held.reason_codes,
                 '(MEDICINE|BATCH|SHIPMENT)_NOT_FOUND(\|(MEDICINE|BATCH|SHIPMENT)_NOT_FOUND)*')
             AND held.source_batch_id <> getvariable('source_batch_id')
       )
),
assessed AS (
    SELECT *,
        CONCAT_WS('|',
            CASE WHEN snapshot_id IS NULL THEN 'SNAPSHOT_ID_REQUIRED' END,
            CASE WHEN snapshot_date IS NULL THEN 'SNAPSHOT_DATE_INVALID' END,
            CASE WHEN warehouse_id IS NULL THEN 'WAREHOUSE_ID_REQUIRED' END,
            CASE WHEN lot_id IS NULL THEN 'LOT_ID_REQUIRED' END,
            CASE WHEN shipment_id IS NULL OR shipment_line_number IS NULL THEN 'INBOUND_SHIPMENT_REQUIRED' END,
            CASE WHEN batch_id IS NULL THEN 'PRODUCTION_BATCH_ID_REQUIRED' END,
            CASE WHEN medicine_id IS NULL THEN 'MEDICINE_ID_REQUIRED' END,
            CASE WHEN medicine_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.medicine AS medicine
                WHERE medicine."MedicineID" = parsed.medicine_id
            ) THEN 'MEDICINE_NOT_FOUND' END,
            CASE WHEN batch_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.manufacturing_batch AS batch
                WHERE batch."ProductionBatchID" = parsed.batch_id
            ) THEN 'BATCH_NOT_FOUND' END,
            CASE WHEN shipment_id IS NOT NULL AND shipment_line_number IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.shipment_line AS line
                WHERE line."ShipmentID" = parsed.shipment_id
                  AND line."ShipmentLineNumber" = parsed.shipment_line_number
            ) THEN 'SHIPMENT_NOT_FOUND' END,
            CASE WHEN expiry_date IS NULL THEN 'EXPIRY_DATE_INVALID' END,
            CASE WHEN days_to_expiry IS NULL THEN 'DAYS_TO_EXPIRY_INVALID' END,
            CASE WHEN inventory_status IS NULL THEN 'INVENTORY_STATUS_REQUIRED' END,
            CASE WHEN opening_qty IS NULL OR received_qty IS NULL OR putaway_qty IS NULL OR quarantine_qty IS NULL
                   OR available_qty IS NULL OR reserved_qty IS NULL OR picked_qty IS NULL OR shipped_qty IS NULL
                   OR transfer_in_qty IS NULL OR transfer_out_qty IS NULL OR damaged_qty IS NULL
                   OR expired_qty IS NULL OR adjustment_qty IS NULL OR closing_qty IS NULL
                 THEN 'QUANTITY_INVALID' END,
            -- adjustments (and cycle-count variance) may be negative; stock and movements may not
            CASE WHEN opening_qty < 0 OR received_qty < 0 OR putaway_qty < 0 OR quarantine_qty < 0
                   OR available_qty < 0 OR reserved_qty < 0 OR picked_qty < 0 OR shipped_qty < 0
                   OR transfer_in_qty < 0 OR transfer_out_qty < 0 OR damaged_qty < 0
                   OR expired_qty < 0 OR closing_qty < 0
                 THEN 'NEGATIVE_INVENTORY_STOCK' END,
            CASE WHEN stockout_flag IS NULL OR near_expiry_flag IS NULL OR fefo_flag IS NULL
                   OR (NULLIF(TRIM("CycleCountPerformedFlag"), '') IS NOT NULL AND cycle_count_flag IS NULL)
                 THEN 'INVALID_FLAG' END
        ) AS reason_codes
    FROM parsed
)
SELECT * FROM assessed;

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.warehouse_inventory', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number", reason_codes, current_timestamp
FROM inventory_assessed
WHERE reason_codes <> '';

CREATE OR REPLACE TEMP TABLE inventory_ranked AS
SELECT
    *,
    ROW_NUMBER() OVER (
        PARTITION BY snapshot_id ORDER BY "_source_ingested_at" DESC, "_source_ods_row_id" DESC
    ) AS snapshot_rank
FROM inventory_assessed
WHERE reason_codes = '';

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.warehouse_inventory', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number", 'DUPLICATE_SNAPSHOT_SUPERSEDED', current_timestamp
FROM inventory_ranked
WHERE snapshot_rank > 1;

CREATE OR REPLACE TEMP TABLE inventory_valid AS
SELECT * FROM inventory_ranked WHERE snapshot_rank = 1;

DELETE FROM silver_db.silver.quarantine_rows
WHERE source_table = 'ods.warehouse_inventory'
  AND source_ods_row_id IN (SELECT "_source_ods_row_id" FROM inventory_valid);

-- SCD1 warehouse name, GLN and capacity: the latest snapshot wins (city/state come from 03)
INSERT INTO silver_db.silver.warehouse ("WarehouseID", "WarehouseGLN", "WarehouseName", "WarehouseTotalCapacityPacks")
SELECT warehouse_id, warehouse_gln, warehouse_name, warehouse_capacity
FROM inventory_valid
QUALIFY ROW_NUMBER() OVER (PARTITION BY warehouse_id ORDER BY snapshot_date DESC, "_source_ods_row_id" DESC) = 1
ON CONFLICT ("WarehouseID") DO UPDATE SET
    "WarehouseGLN" = EXCLUDED."WarehouseGLN",
    "WarehouseName" = EXCLUDED."WarehouseName",
    "WarehouseTotalCapacityPacks" = EXCLUDED."WarehouseTotalCapacityPacks";

INSERT OR REPLACE INTO silver_db.silver.warehouse_inventory
SELECT
    snapshot_id, snapshot_date, lot_id, shipment_id, shipment_line_number, batch_id, medicine_id,
    warehouse_id, storage_zone_id, storage_condition, expiry_date, days_to_expiry,
    CASE
        WHEN days_to_expiry <= 0 THEN 'Expired'
        WHEN days_to_expiry <= 30 THEN '<=30 Days Critical'
        WHEN days_to_expiry <= 60 THEN '31-60 Days Warning'
        WHEN days_to_expiry <= 90 THEN '61-90 Days Watch'
        ELSE '>90 Days Safe'
    END,
    inventory_status, opening_qty, received_qty, putaway_qty, quarantine_qty, available_qty,
    reserved_qty, picked_qty, shipped_qty, transfer_in_qty, transfer_out_qty, damaged_qty,
    expired_qty, adjustment_qty, closing_qty, stockout_flag, near_expiry_flag, fefo_flag,
    cycle_count_flag, cycle_count_variance, dock_to_stock_hours, picking_accuracy_pct,
    bin_capacity, activity_status,
    "_source_ods_row_id", "_source_batch_id", "_source_file", "_source_row_number", "_source_ingested_at"
FROM inventory_valid;

INSERT INTO silver_db.silver.dq_warnings
SELECT 'ods.warehouse_inventory', "_source_ods_row_id", "_source_batch_id", 'WAREHOUSE_STOCK_BALANCE_VARIANCE',
       'Closing differs from opening + received + transfer in - shipped - transfer out - damaged - expired + adjustment',
       current_timestamp
FROM inventory_valid
WHERE closing_qty <> opening_qty + received_qty + transfer_in_qty - shipped_qty - transfer_out_qty
                     - damaged_qty - expired_qty + adjustment_qty
ON CONFLICT (source_table, source_ods_row_id, warning_code) DO NOTHING;

INSERT INTO silver_db.silver.dq_warnings
SELECT 'ods.warehouse_inventory', "_source_ods_row_id", "_source_batch_id", 'STOCK_BUCKET_VARIANCE',
       'Available + reserved + quarantine differs from closing', current_timestamp
FROM inventory_valid
WHERE available_qty + reserved_qty + quarantine_qty <> closing_qty
ON CONFLICT (source_table, source_ods_row_id, warning_code) DO NOTHING;

-- ---------------------------------------------------------------- derived stock positions
-- Rebuilt from all of Silver after every batch (about 100k rows, takes well under a second),
-- so the 28-day demand window is always right, also across monthly batches.
DELETE FROM silver_db.silver.inventory_position;

INSERT INTO silver_db.silver.inventory_position
WITH daily AS (
    SELECT "WarehouseID", "MedicineID", "SnapshotDate",
           SUM("ClosingQuantityPacks") AS closing_qty,
           SUM("ShippedQuantityPacks") AS shipped_qty
    FROM silver_db.silver.warehouse_inventory
    GROUP BY "WarehouseID", "MedicineID", "SnapshotDate"
),
demand AS (
    -- average daily shipments over the last 28 calendar days (days without rows count as 0);
    -- a position younger than 28 days is averaged over the days it has existed
    SELECT *,
        SUM(shipped_qty) OVER last_28_days
            / LEAST(28, DATE_DIFF('day', MIN("SnapshotDate") OVER position_history, "SnapshotDate") + 1)
            AS avg_daily
    FROM daily
    WINDOW position_history AS (PARTITION BY "WarehouseID", "MedicineID"),
           last_28_days AS (PARTITION BY "WarehouseID", "MedicineID" ORDER BY "SnapshotDate"
                            RANGE BETWEEN INTERVAL 27 DAYS PRECEDING AND CURRENT ROW)
),
policy AS (
    -- the latest master-data policy for each medicine
    SELECT "MedicineID", "SafetyStockDays", "ManufacturingLeadTimeDays", "ReorderReviewCycleDays"
    FROM silver_db.silver.medicine
    QUALIFY ROW_NUMBER() OVER (PARTITION BY "MedicineID" ORDER BY "EffectiveFromDate" DESC) = 1
),
thresholds AS (
    SELECT
        d.*,
        CAST(ROUND(d.avg_daily * p."SafetyStockDays") AS INTEGER) AS safety_stock,
        CAST(ROUND(d.avg_daily * (p."ManufacturingLeadTimeDays" + p."SafetyStockDays")) AS INTEGER) AS reorder_point,
        CAST(ROUND(d.avg_daily * (p."ManufacturingLeadTimeDays" + p."SafetyStockDays"
                                  + p."ReorderReviewCycleDays")) AS INTEGER) AS max_stock
    FROM demand AS d
    JOIN policy AS p USING ("MedicineID")
)
SELECT
    "WarehouseID", "MedicineID", "SnapshotDate", closing_qty, shipped_qty,
    ROUND(avg_daily, 2), safety_stock, reorder_point, max_stock,
    ROUND(closing_qty / NULLIF(avg_daily, 0), 2),
    CASE
        WHEN closing_qty = 0 THEN 'Stockout'
        WHEN closing_qty <= safety_stock THEN 'Low Stock - Stockout Risk'
        WHEN closing_qty > max_stock THEN 'Overstock'
        ELSE 'Normal'
    END
FROM thresholds;

INSERT INTO silver_db.silver.processed_bronze_batches
SELECT
    'ods.warehouse_inventory',
    getvariable('source_batch_id'),
    getvariable('silver_batch_id'),
    (SELECT COUNT(*) FROM bronze_source.bronze.warehouse_inventory
     WHERE "_source_batch_id" = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM inventory_valid),
    (SELECT COUNT(*) FROM silver_db.silver.quarantine_rows
     WHERE source_table = 'ods.warehouse_inventory'
       AND source_batch_id = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM silver_db.silver.dq_warnings
     WHERE source_table = 'ods.warehouse_inventory'
       AND source_batch_id = getvariable('source_batch_id')),
    current_timestamp
ON CONFLICT (source_table, source_batch_id) DO NOTHING;
