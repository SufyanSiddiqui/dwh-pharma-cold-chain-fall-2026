-- Derived stock positions: one row per warehouse x medicine x snapshot day.
-- Rebuilt from all of Silver at the end of every Silver run and after purge_month
-- (about 100k rows, well under a second), so the 28-day demand window is always right.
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
