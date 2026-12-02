-- Phase 2 (IER) Power BI tables: one page, ONE TABLE PER VISUAL, no slicers, no DAX.
-- Every number, %, status text, colour, sort order and takeaway title is calculated here;
-- in Power BI you only drag columns into the visual.
--
--   ier_kpi_cards                  4 KPI cards + freshness stamp (one row)
--   ier_stock_status_by_warehouse  where stock is short or excess (100% stacked bar)
--   ier_expiry_value_by_warehouse  where stock is about to expire, and how soon (stacked bar)
--   ier_action_list                what to do today (table)
--
-- Rebuilt after every Gold load (phase2_gold_ier.refresh_summary_tables). Numbers are DOUBLE/BIGINT
-- and timestamps plain TIMESTAMP (UTC), so the DuckDB ODBC driver hands them to Power BI as numbers/dates.

CREATE SCHEMA IF NOT EXISTS gold.powerbi;

-- remove the tables of the earlier multi-page design, if present
DROP TABLE IF EXISTS gold.powerbi.ier_filter_warehouse;
DROP TABLE IF EXISTS gold.powerbi.ier_filter_cold_chain;
DROP TABLE IF EXISTS gold.powerbi.ier_freshness;
DROP TABLE IF EXISTS gold.powerbi.ier_expiry_value_by_bucket;
DROP TABLE IF EXISTS gold.powerbi.ier_fefo_wastage_trend;
DROP TABLE IF EXISTS gold.powerbi.ier_top_near_expiry_medicines;
DROP TABLE IF EXISTS gold.powerbi.ier_attention_positions;
DROP TABLE IF EXISTS gold.powerbi.ier_attention_lots;

-- ---------------------------------------------------------------- text helpers
CREATE OR REPLACE TEMP MACRO pct_text(x) AS
    CASE WHEN x IS NULL THEN 'No data' ELSE printf('%.1f%%', x) END;
CREATE OR REPLACE TEMP MACRO usd_text(x) AS
    CASE WHEN x IS NULL THEN 'No data'
         WHEN abs(x) >= 1000000 THEN printf('$%.2fM', x / 1000000)
         WHEN abs(x) >= 1000 THEN printf('$%.1fK', x / 1000)
         ELSE printf('$%.0f', x) END;
-- change vs an earlier value, e.g. '▲ 1.2 pts vs 30 Nov'; the arrow means colour is never the only signal
CREATE OR REPLACE TEMP MACRO delta_pts(now_value, before_value, before_label) AS
    CASE WHEN now_value IS NULL OR before_value IS NULL THEN 'no value for ' || before_label
         WHEN round(now_value - before_value, 1) = 0 THEN 'no change vs ' || before_label
         WHEN now_value > before_value THEN printf('▲ %.1f pts vs %s', now_value - before_value, before_label)
         ELSE printf('▼ %.1f pts vs %s', before_value - now_value, before_label) END;
-- red = needs action, green = on target, grey = no data
CREATE OR REPLACE TEMP MACRO status_color(is_bad) AS
    CASE WHEN is_bad IS NULL THEN '#64748B' WHEN is_bad THEN '#B91C1C' ELSE '#15803D' END;

-- ---------------------------------------------------------------- base rows (temp)
CREATE OR REPLACE TEMP TABLE lot_rows AS
SELECT
    d.FullDate AS SnapshotDate,
    w.WarehouseID, w.WarehouseName,
    m.GenericName, m.ColdChainFlag,
    j.StockStatusFlag, j.FEFOComplianceFlag,
    f.WarehouseLotID, f.ClosingQuantityPacks, f.ShippedQuantityPacks, f.DaysToExpiry,
    f.SafetyStockPacks, f.MaxStockPacks, f.DaysOfSupply,
    CAST(f.ClosingQuantityPacks * m.UnitManufacturingCostUSD AS DOUBLE) AS ValueAtCostUSD  -- cost valid that day
FROM gold.fact_warehouse_inventory AS f
JOIN gold.dim_date AS d ON d.DateKey = f.SnapshotDateKey
JOIN gold.dim_warehouse AS w ON w.WarehouseKey = f.WarehouseKey
JOIN gold.dim_medicine AS m ON m.MedicineKey = f.MedicineKey
JOIN gold.junk_inventory_status AS j ON j.InventoryStatusKey = f.InventoryStatusKey;

-- latest snapshot day, the same day a month earlier, and their months
CREATE OR REPLACE TEMP TABLE report_dates AS
WITH latest AS (SELECT MAX(SnapshotDate) AS latest_date FROM lot_rows)
SELECT
    latest_date,
    (SELECT MAX(SnapshotDate) FROM lot_rows WHERE SnapshotDate <= latest_date - INTERVAL 1 MONTH) AS prior_date,
    CAST(date_trunc('month', latest_date) AS DATE) AS latest_month,
    CAST(date_trunc('month', latest_date) - INTERVAL 1 MONTH AS DATE) AS prior_month
FROM latest;

-- one row per position (warehouse x medicine x day); all lots of a position share its stock status
CREATE OR REPLACE TEMP TABLE position_rows AS
SELECT SnapshotDate, WarehouseID, WarehouseName, GenericName, StockStatusFlag,
       CAST(SUM(ClosingQuantityPacks) AS BIGINT) AS ClosingPacks,
       MAX(SafetyStockPacks) AS SafetyStockPacks, MAX(MaxStockPacks) AS MaxStockPacks,
       CAST(MAX(DaysOfSupply) AS DOUBLE) AS DaysOfSupply
FROM lot_rows
GROUP BY ALL;

-- ---------------------------------------------------------------- visuals 1-4: KPI cards (one row)
CREATE OR REPLACE TABLE gold.powerbi.ier_kpi_cards AS
WITH stock AS (
    -- share of warehouse x medicine positions at or below safety stock (incl. stockouts)
    SELECT
        100.0 * COUNT(*) FILTER (WHERE SnapshotDate = d.latest_date
                                   AND StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk'))
              / NULLIF(COUNT(*) FILTER (WHERE SnapshotDate = d.latest_date), 0) AS now_pct,
        100.0 * COUNT(*) FILTER (WHERE SnapshotDate = d.prior_date
                                   AND StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk'))
              / NULLIF(COUNT(*) FILTER (WHERE SnapshotDate = d.prior_date), 0) AS before_pct
    FROM position_rows, report_dates AS d
),
expiry AS (
    -- stock value (at manufacturing cost) in lots that expire within 90 days
    SELECT
        COALESCE(SUM(ValueAtCostUSD) FILTER (WHERE SnapshotDate = d.latest_date AND DaysToExpiry BETWEEN 1 AND 90), 0)
            AS now_usd,
        COALESCE(SUM(ValueAtCostUSD) FILTER (WHERE SnapshotDate = d.prior_date AND DaysToExpiry BETWEEN 1 AND 90), 0)
            AS before_usd
    FROM lot_rows, report_dates AS d
),
fefo AS (
    -- shipped packs that followed first-expired-first-out, latest month vs the month before
    SELECT
        100.0 * SUM(ShippedQuantityPacks) FILTER (WHERE SnapshotDate >= d.latest_month AND FEFOComplianceFlag)
              / NULLIF(SUM(ShippedQuantityPacks) FILTER (WHERE SnapshotDate >= d.latest_month), 0) AS now_pct,
        100.0 * SUM(ShippedQuantityPacks) FILTER (WHERE SnapshotDate < d.latest_month AND FEFOComplianceFlag)
              / NULLIF(SUM(ShippedQuantityPacks) FILTER (WHERE SnapshotDate < d.latest_month), 0) AS before_pct
    FROM lot_rows, report_dates AS d
    WHERE SnapshotDate >= d.prior_month AND SnapshotDate <= d.latest_date
),
otif AS (
    -- plant-to-warehouse delivery lines on time and in full, latest month vs the month before
    SELECT
        COUNT(*) FILTER (WHERE ad.FullDate >= d.latest_month) AS now_lines,
        100.0 * COUNT(*) FILTER (WHERE ad.FullDate >= d.latest_month AND jp.OTIFFlag)
              / NULLIF(COUNT(*) FILTER (WHERE ad.FullDate >= d.latest_month), 0) AS now_pct,
        100.0 * COUNT(*) FILTER (WHERE ad.FullDate < d.latest_month AND jp.OTIFFlag)
              / NULLIF(COUNT(*) FILTER (WHERE ad.FullDate < d.latest_month), 0) AS before_pct
    FROM gold.fact_manufacturer_delivery AS fd
    JOIN gold.dim_date AS ad ON ad.DateKey = fd.ActualDeliveryDateKey
    JOIN gold.junk_shipment_profile AS jp ON jp.ShipmentProfileKey = fd.ShipmentProfileKey
    CROSS JOIN report_dates AS d
    WHERE ad.FullDate >= d.prior_month AND ad.FullDate <= last_day(d.latest_month)
)
SELECT
    -- Stockout risk (target <= 5%)
    ROUND(s.now_pct, 1) AS StockoutRiskPct,
    pct_text(s.now_pct) AS StockoutRiskText,
    CASE WHEN s.now_pct > 5 THEN 'Above 5% target' ELSE 'Within 5% target' END
        || ' · ' || delta_pts(s.now_pct, s.before_pct, strftime(d.prior_date, '%d %b')) AS StockoutRiskDetail,
    status_color(s.now_pct > 5) AS StockoutRiskColor,
    -- Near-expiry value (limit $25K)
    ROUND(e.now_usd, 2) AS NearExpiryValueUSD,
    usd_text(e.now_usd) AS NearExpiryValueText,
    CASE WHEN e.now_usd > 25000 THEN 'Above $25K limit' ELSE 'Within $25K limit' END
        || ' · was ' || usd_text(e.before_usd) || ' on ' || strftime(d.prior_date, '%d %b') AS NearExpiryDetail,
    status_color(e.now_usd > 25000) AS NearExpiryColor,
    -- FEFO compliance (target >= 95%)
    ROUND(f.now_pct, 1) AS FEFOCompliancePct,
    pct_text(f.now_pct) AS FEFOComplianceText,
    CASE WHEN f.now_pct < 95 THEN 'Below 95% target' ELSE 'Meets 95% target' END
        || ' · ' || strftime(d.latest_month, '%b %Y') || ' · '
        || delta_pts(f.now_pct, f.before_pct, strftime(d.prior_month, '%b')) AS FEFOComplianceDetail,
    status_color(f.now_pct < 95) AS FEFOComplianceColor,
    -- Replenishment OTIF (target >= 96%)
    ROUND(o.now_pct, 1) AS ReplenishmentOTIFPct,
    pct_text(o.now_pct) AS ReplenishmentOTIFText,
    CASE WHEN o.now_pct IS NULL THEN 'No deliveries in ' || strftime(d.latest_month, '%b %Y')
         ELSE CASE WHEN o.now_pct < 96 THEN 'Below 96% target' ELSE 'Meets 96% target' END
              || ' · ' || strftime(d.latest_month, '%b %Y') || ', ' || o.now_lines || ' deliveries · '
              || delta_pts(o.now_pct, o.before_pct, strftime(d.prior_month, '%b')) END AS ReplenishmentOTIFDetail,
    status_color(o.now_pct < 96) AS ReplenishmentOTIFColor,
    -- freshness stamp for the page header
    d.latest_date AS LatestSnapshotDate,
    'Inventory as of ' || strftime(d.latest_date, '%d %b %Y') || ' · Gold loaded '
        || strftime(timezone('UTC', (SELECT MAX(_loaded_at) FROM gold.fact_warehouse_inventory)), '%d %b %Y %H:%M')
        || ' UTC' AS FreshnessText
FROM stock AS s, expiry AS e, fefo AS f, otif AS o, report_dates AS d;

-- ---------------------------------------------------------------- visual 5: stock status by warehouse (100% stacked bar)
CREATE OR REPLACE TABLE gold.powerbi.ier_stock_status_by_warehouse AS
WITH statuses AS (
    SELECT * FROM (VALUES ('Stockout', 1, '#7F1D1D'), ('Low Stock - Stockout Risk', 2, '#B91C1C'),
                          ('Normal', 3, '#94A3B8'), ('Overstock', 4, '#1E3A8A')) AS t(StockStatus, StatusSort, StatusColor)
),
counts AS (
    SELECT WarehouseName, StockStatusFlag AS StockStatus, COUNT(*) AS Positions
    FROM position_rows, report_dates AS d
    WHERE SnapshotDate = d.latest_date
    GROUP BY ALL
),
shares AS (
    SELECT w.WarehouseName AS Warehouse, s.*, COALESCE(c.Positions, 0) AS Positions,
        ROUND(100.0 * COALESCE(c.Positions, 0) / NULLIF(SUM(c.Positions) OVER per_warehouse, 0), 1) AS SharePct,
        ROUND(100.0 * SUM(CASE WHEN s.StatusSort <= 2 THEN c.Positions ELSE 0 END) OVER per_warehouse
              / NULLIF(SUM(c.Positions) OVER per_warehouse, 0), 1) AS WarehouseStockoutRiskPct
    FROM gold.dim_warehouse AS w
    CROSS JOIN statuses AS s
    LEFT JOIN counts AS c ON c.WarehouseName = w.WarehouseName AND c.StockStatus = s.StockStatus
    WHERE w.WarehouseKey > 0
    WINDOW per_warehouse AS (PARTITION BY w.WarehouseName)
)
SELECT *,
    arg_max(Warehouse, WarehouseStockoutRiskPct) OVER () || ' has the highest stockout risk: '
        || pct_text(MAX(WarehouseStockoutRiskPct) OVER ()) || ' of its medicines are at or below safety stock'
        AS Title
FROM shares;

-- ---------------------------------------------------------------- visual 6: near-expiry value by warehouse (stacked bar)
CREATE OR REPLACE TABLE gold.powerbi.ier_expiry_value_by_warehouse AS
WITH buckets AS (
    SELECT * FROM (VALUES ('Within 30 days', 1, '#B91C1C', 1, 30),
                          ('31-60 days', 2, '#B45309', 31, 60),
                          ('61-90 days', 3, '#94A3B8', 61, 90)) AS t(ExpiryBucket, BucketSort, BucketColor, from_day, to_day)
),
sums AS (
    SELECT w.WarehouseName AS Warehouse, b.ExpiryBucket, b.BucketSort, b.BucketColor,
           ROUND(COALESCE(SUM(l.ValueAtCostUSD), 0), 2) AS AtRiskValueUSD,
           CAST(COALESCE(SUM(l.ClosingQuantityPacks), 0) AS BIGINT) AS AtRiskPacks
    FROM gold.dim_warehouse AS w
    CROSS JOIN buckets AS b
    CROSS JOIN report_dates AS d
    LEFT JOIN lot_rows AS l
      ON l.WarehouseName = w.WarehouseName AND l.SnapshotDate = d.latest_date
     AND l.DaysToExpiry BETWEEN b.from_day AND b.to_day
    WHERE w.WarehouseKey > 0
    GROUP BY ALL
)
SELECT *,
    ROUND(SUM(AtRiskValueUSD) OVER (PARTITION BY Warehouse), 2) AS WarehouseTotalUSD,
    CASE WHEN SUM(AtRiskValueUSD) OVER () = 0 THEN 'No stock expires within 90 days'
         ELSE usd_text(SUM(AtRiskValueUSD) OVER ()) || ' of stock expires within 90 days; '
              || arg_max(Warehouse, AtRiskValueUSD) OVER () || ' holds the largest part' END AS Title
FROM sums;

-- ---------------------------------------------------------------- visual 7: action list (table)
-- Positions at or below safety stock (reorder) and lots that expire within 30 days (ship or move first).
CREATE OR REPLACE TABLE gold.powerbi.ier_action_list AS
WITH actions AS (
    SELECT
        CASE WHEN p.StockStatusFlag = 'Stockout' THEN 1 ELSE 2 END AS Priority,
        p.WarehouseName AS Warehouse,
        p.GenericName AS Medicine,
        CASE WHEN p.StockStatusFlag = 'Stockout' THEN 'Out of stock' ELSE 'Below safety stock' END AS Issue,
        p.ClosingPacks AS StockPacks,
        CAST(NULL AS DOUBLE) AS ValueAtCostUSD,
        'Order ' || GREATEST(p.MaxStockPacks - p.ClosingPacks, 0) || ' packs' AS Action,  -- refill to max stock
        ROUND(p.DaysOfSupply, 1) AS DaysLeft                                              -- days of supply
    FROM position_rows AS p, report_dates AS d
    WHERE p.SnapshotDate = d.latest_date AND p.StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk')
    UNION ALL
    SELECT
        3,
        l.WarehouseName,
        l.GenericName,
        'Lot ' || l.WarehouseLotID || ' expires in ' || l.DaysToExpiry || ' days',
        CAST(l.ClosingQuantityPacks AS BIGINT),
        ROUND(l.ValueAtCostUSD, 2),
        CASE WHEN l.ColdChainFlag THEN 'Move to a faster-moving warehouse' ELSE 'Ship this lot first (FEFO)' END,
        CAST(l.DaysToExpiry AS DOUBLE)                                                    -- days until expiry
    FROM lot_rows AS l, report_dates AS d
    WHERE l.SnapshotDate = d.latest_date AND l.DaysToExpiry BETWEEN 1 AND 30 AND l.ClosingQuantityPacks > 0
)
SELECT *,
    COUNT(*) OVER () || ' actions: ' || COUNT(*) FILTER (WHERE Priority = 1) OVER () || ' out of stock, '
        || COUNT(*) FILTER (WHERE Priority = 2) OVER () || ' below safety stock, '
        || COUNT(*) FILTER (WHERE Priority = 3) OVER () || ' lots expiring within 30 days' AS Title
FROM actions;
