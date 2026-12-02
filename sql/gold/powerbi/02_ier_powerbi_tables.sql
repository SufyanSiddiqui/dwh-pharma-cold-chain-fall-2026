-- Phase 2 (IER) Power BI tables: ONE TABLE PER VISUAL, already at the grain the visual shows.
-- Every number, %, status, colour, sort order and takeaway title is calculated here,
-- so the report needs no DAX: drag the columns into the visual and you are done.
--
-- Filters without DAX: every table that a slicer filters has two scope columns,
--   WarehouseScope  = a warehouse name or 'All warehouses'
--   ColdChainScope  = 'Cold chain (2-8 C)', 'Ambient' or 'All medicines'
-- and holds a pre-calculated row for every combination. The two slicers come from
-- ier_filter_warehouse and ier_filter_cold_chain (single select), so exactly one scope
-- is active and a % is never added up across rows.
--
-- Rebuilt after every Gold load (phase2_gold_ier.refresh_summary_tables). Numbers are DOUBLE and
-- timestamps plain TIMESTAMP (UTC) so the DuckDB ODBC driver hands them to Power BI as numbers/dates.

CREATE SCHEMA IF NOT EXISTS gold.powerbi;

-- ---------------------------------------------------------------- text helpers
CREATE OR REPLACE TEMP MACRO pct_text(x) AS
    CASE WHEN x IS NULL THEN 'No data' ELSE printf('%.1f%%', x) END;
CREATE OR REPLACE TEMP MACRO usd_text(x) AS
    CASE WHEN x IS NULL THEN 'No data'
         WHEN abs(x) >= 1000000 THEN printf('$%.2fM', x / 1000000)
         WHEN abs(x) >= 1000 THEN printf('$%.1fK', x / 1000)
         ELSE printf('$%.0f', x) END;
-- change vs an earlier value, e.g. '▲ 1.2 pts vs 30 Nov'; ▲/▼ so colour is never the only signal
CREATE OR REPLACE TEMP MACRO delta_pts(now_value, before_value, before_label) AS
    CASE WHEN now_value IS NULL OR before_value IS NULL THEN 'no value for ' || before_label
         WHEN round(now_value - before_value, 1) = 0 THEN 'no change vs ' || before_label
         WHEN now_value > before_value THEN printf('▲ %.1f pts vs %s', now_value - before_value, before_label)
         ELSE printf('▼ %.1f pts vs %s', before_value - now_value, before_label) END;
CREATE OR REPLACE TEMP MACRO delta_pct(now_value, before_value, before_label) AS
    CASE WHEN now_value IS NULL OR before_value IS NULL THEN 'no value for ' || before_label
         WHEN round(now_value, 2) = round(before_value, 2) THEN 'no change vs ' || before_label
         WHEN before_value = 0 THEN 'up from $0 on ' || before_label
         WHEN now_value > before_value
             THEN printf('▲ %.1f%% vs %s', 100 * (now_value - before_value) / before_value, before_label)
         ELSE printf('▼ %.1f%% vs %s', 100 * (before_value - now_value) / before_value, before_label) END;
-- one colour meaning everywhere: red = needs action, green = on target, grey = no data / neutral
CREATE OR REPLACE TEMP MACRO status_color(is_bad) AS
    CASE WHEN is_bad IS NULL THEN '#64748B' WHEN is_bad THEN '#B91C1C' ELSE '#15803D' END;

-- ---------------------------------------------------------------- slicer tables
CREATE OR REPLACE TABLE gold.powerbi.ier_filter_warehouse AS
SELECT 'All warehouses' AS WarehouseScope, 0 AS SortOrder
UNION ALL
SELECT WarehouseName, CAST(ROW_NUMBER() OVER (ORDER BY WarehouseID) AS INTEGER)
FROM gold.dim_warehouse WHERE WarehouseKey > 0;

CREATE OR REPLACE TABLE gold.powerbi.ier_filter_cold_chain AS
SELECT * FROM (VALUES ('All medicines', 0), ('Cold chain (2-8 C)', 1), ('Ambient', 2)) AS t(ColdChainScope, SortOrder);

CREATE OR REPLACE TEMP TABLE scope_grid AS
SELECT w.WarehouseScope, c.ColdChainScope
FROM gold.powerbi.ier_filter_warehouse AS w, gold.powerbi.ier_filter_cold_chain AS c;

-- ---------------------------------------------------------------- base rows (temp)
CREATE OR REPLACE TEMP TABLE lot_rows AS
SELECT
    d.FullDate AS SnapshotDate,
    w.WarehouseID, w.WarehouseName,
    m.MedicineID, m.GenericName, m.DiseaseCategory,
    CASE WHEN m.ColdChainFlag THEN 'Cold chain (2-8 C)' ELSE 'Ambient' END AS ColdChain,
    j.StockStatusFlag, j.ExpiryRiskBucket, j.FEFOComplianceFlag,
    f.WarehouseLotID, f.ProductionBatchID, f.ClosingQuantityPacks, f.ShippedQuantityPacks,
    f.ExpiredQuantityPacks, f.DamagedQuantityPacks, f.DaysToExpiry,
    f.SafetyStockPacks, f.ReorderPointPacks, f.MaxStockPacks, f.DaysOfSupply,
    ed.FullDate AS ExpiryDate,
    CAST(f.ClosingQuantityPacks * m.UnitManufacturingCostUSD AS DOUBLE) AS ValueAtCostUSD
FROM gold.fact_warehouse_inventory AS f
JOIN gold.dim_date AS d ON d.DateKey = f.SnapshotDateKey
JOIN gold.dim_date AS ed ON ed.DateKey = f.ExpiryDateKey
JOIN gold.dim_warehouse AS w ON w.WarehouseKey = f.WarehouseKey
JOIN gold.dim_medicine AS m ON m.MedicineKey = f.MedicineKey   -- cost of the version valid that day
JOIN gold.junk_inventory_status AS j ON j.InventoryStatusKey = f.InventoryStatusKey;

-- latest snapshot day, the same day one month earlier, and the matching months
CREATE OR REPLACE TEMP TABLE report_dates AS
WITH latest AS (SELECT MAX(SnapshotDate) AS latest_date FROM lot_rows)
SELECT
    latest_date,
    (SELECT MAX(SnapshotDate) FROM lot_rows WHERE SnapshotDate <= latest_date - INTERVAL 1 MONTH) AS prior_date,
    CAST(date_trunc('month', latest_date) AS DATE) AS latest_month,
    CAST(date_trunc('month', latest_date) - INTERVAL 1 MONTH AS DATE) AS prior_month
FROM latest;

-- one row per position (warehouse x medicine x day); all lots of a position share its status
CREATE OR REPLACE TEMP TABLE position_rows AS
SELECT SnapshotDate, WarehouseID, WarehouseName, MedicineID, GenericName, DiseaseCategory, ColdChain,
       StockStatusFlag,
       CAST(SUM(ClosingQuantityPacks) AS BIGINT) AS ClosingPacks,
       MAX(SafetyStockPacks) AS SafetyStockPacks, MAX(ReorderPointPacks) AS ReorderPointPacks,
       MAX(MaxStockPacks) AS MaxStockPacks, CAST(MAX(DaysOfSupply) AS DOUBLE) AS DaysOfSupply
FROM lot_rows
GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE delivery_rows AS
SELECT
    CAST(date_trunc('month', ad.FullDate) AS DATE) AS DeliveryMonth,
    w.WarehouseName,
    CASE WHEN m.ColdChainFlag THEN 'Cold chain (2-8 C)' ELSE 'Ambient' END AS ColdChain,
    jp.OTIFFlag
FROM gold.fact_manufacturer_delivery AS fd
JOIN gold.dim_date AS ad ON ad.DateKey = fd.ActualDeliveryDateKey
JOIN gold.dim_warehouse AS w ON w.WarehouseKey = fd.DestinationWarehouseKey
JOIN gold.dim_medicine AS m ON m.MedicineKey = fd.MedicineKey
JOIN gold.junk_shipment_profile AS jp ON jp.ShipmentProfileKey = fd.ShipmentProfileKey;

-- Each base row counted once in its own scope and once in the 'All ...' scope
CREATE OR REPLACE TEMP MACRO warehouse_scope(all_warehouses, name) AS
    CASE WHEN all_warehouses THEN 'All warehouses' ELSE name END;
CREATE OR REPLACE TEMP MACRO cold_chain_scope(all_medicines, label) AS
    CASE WHEN all_medicines THEN 'All medicines' ELSE label END;
CREATE OR REPLACE TEMP TABLE both_ways AS SELECT * FROM (VALUES (TRUE), (FALSE)) AS t(flag);

CREATE OR REPLACE TEMP TABLE scoped_lots AS
SELECT l.*, warehouse_scope(a.flag, l.WarehouseName) AS WarehouseScope, cold_chain_scope(b.flag, l.ColdChain) AS ColdChainScope
FROM lot_rows AS l, both_ways AS a, both_ways AS b;

CREATE OR REPLACE TEMP TABLE scoped_positions AS
SELECT p.*, warehouse_scope(a.flag, p.WarehouseName) AS WarehouseScope, cold_chain_scope(b.flag, p.ColdChain) AS ColdChainScope
FROM position_rows AS p, both_ways AS a, both_ways AS b;

CREATE OR REPLACE TEMP TABLE scoped_deliveries AS
SELECT r.*, warehouse_scope(a.flag, r.WarehouseName) AS WarehouseScope, cold_chain_scope(b.flag, r.ColdChain) AS ColdChainScope
FROM delivery_rows AS r, both_ways AS a, both_ways AS b;

-- ---------------------------------------------------------------- freshness stamp (no slicer)
CREATE OR REPLACE TABLE gold.powerbi.ier_freshness AS
SELECT
    d.latest_date AS LatestSnapshotDate,
    CAST(timezone('UTC', (SELECT MAX(_loaded_at) FROM gold.fact_warehouse_inventory)) AS TIMESTAMP) AS GoldLoadedAtUTC,
    'Inventory as of ' || strftime(d.latest_date, '%d %b %Y')
        || ' · Gold loaded ' || strftime(timezone('UTC', (SELECT MAX(_loaded_at) FROM gold.fact_warehouse_inventory)),
                                         '%d %b %Y %H:%M') || ' UTC' AS FreshnessText
FROM report_dates AS d;

-- ---------------------------------------------------------------- visual 1-4: KPI cards (one row per scope)
CREATE OR REPLACE TABLE gold.powerbi.ier_kpi_cards AS
WITH stock AS (
    SELECT WarehouseScope, ColdChainScope,
        100.0 * COUNT(*) FILTER (WHERE SnapshotDate = d.latest_date
                                   AND StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk'))
              / NULLIF(COUNT(*) FILTER (WHERE SnapshotDate = d.latest_date), 0) AS now_pct,
        100.0 * COUNT(*) FILTER (WHERE SnapshotDate = d.prior_date
                                   AND StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk'))
              / NULLIF(COUNT(*) FILTER (WHERE SnapshotDate = d.prior_date), 0) AS before_pct
    FROM scoped_positions, report_dates AS d
    WHERE SnapshotDate IN (d.latest_date, d.prior_date)
    GROUP BY WarehouseScope, ColdChainScope
),
expiry AS (
    SELECT WarehouseScope, ColdChainScope,
        SUM(ValueAtCostUSD) FILTER (WHERE SnapshotDate = d.latest_date AND DaysToExpiry BETWEEN 1 AND 90) AS now_usd,
        SUM(ValueAtCostUSD) FILTER (WHERE SnapshotDate = d.latest_date AND DaysToExpiry BETWEEN 1 AND 30) AS critical_usd,
        SUM(ValueAtCostUSD) FILTER (WHERE SnapshotDate = d.prior_date AND DaysToExpiry BETWEEN 1 AND 90) AS before_usd
    FROM scoped_lots, report_dates AS d
    WHERE SnapshotDate IN (d.latest_date, d.prior_date)
    GROUP BY WarehouseScope, ColdChainScope
),
fefo AS (
    SELECT WarehouseScope, ColdChainScope,
        100.0 * SUM(ShippedQuantityPacks) FILTER (WHERE SnapshotDate >= d.latest_month AND FEFOComplianceFlag)
              / NULLIF(SUM(ShippedQuantityPacks) FILTER (WHERE SnapshotDate >= d.latest_month), 0) AS now_pct,
        100.0 * SUM(ShippedQuantityPacks) FILTER (WHERE SnapshotDate < d.latest_month AND FEFOComplianceFlag)
              / NULLIF(SUM(ShippedQuantityPacks) FILTER (WHERE SnapshotDate < d.latest_month), 0) AS before_pct
    FROM scoped_lots, report_dates AS d
    WHERE SnapshotDate >= d.prior_month AND SnapshotDate <= d.latest_date
    GROUP BY WarehouseScope, ColdChainScope
),
otif AS (
    -- few deliveries per warehouse and month, so OTIF uses the last 3 months up to the snapshot month
    SELECT WarehouseScope, ColdChainScope,
        COUNT(*) FILTER (WHERE DeliveryMonth > d.latest_month - INTERVAL 3 MONTH) AS now_lines,
        100.0 * COUNT(*) FILTER (WHERE DeliveryMonth > d.latest_month - INTERVAL 3 MONTH AND OTIFFlag)
              / NULLIF(COUNT(*) FILTER (WHERE DeliveryMonth > d.latest_month - INTERVAL 3 MONTH), 0) AS now_pct,
        100.0 * COUNT(*) FILTER (WHERE DeliveryMonth <= d.latest_month - INTERVAL 3 MONTH AND OTIFFlag)
              / NULLIF(COUNT(*) FILTER (WHERE DeliveryMonth <= d.latest_month - INTERVAL 3 MONTH), 0) AS before_pct
    FROM scoped_deliveries, report_dates AS d
    WHERE DeliveryMonth > d.latest_month - INTERVAL 6 MONTH AND DeliveryMonth <= d.latest_month
    GROUP BY WarehouseScope, ColdChainScope
)
SELECT
    g.WarehouseScope,
    g.ColdChainScope,
    -- Stockout risk: share of warehouse x medicine positions at or below safety stock (target <= 5%)
    ROUND(s.now_pct, 1) AS StockoutRiskPct,
    pct_text(s.now_pct) AS StockoutRiskText,
    CASE WHEN s.now_pct IS NULL THEN 'No stock positions'
         ELSE CASE WHEN s.now_pct > 5 THEN 'Above 5% target' ELSE 'Within 5% target' END
              || ' · ' || delta_pts(s.now_pct, s.before_pct, strftime(d.prior_date, '%d %b')) END
        AS StockoutRiskDetail,
    status_color(s.now_pct > 5) AS StockoutRiskColor,
    -- Near-expiry value: stock expiring within 90 days at manufacturing cost (alert: <= 30 days > $25K or +5% MoM)
    ROUND(COALESCE(e.now_usd, 0), 2) AS NearExpiryValueUSD,
    usd_text(COALESCE(e.now_usd, 0)) AS NearExpiryValueText,
    CASE WHEN COALESCE(e.critical_usd, 0) > 25000 OR COALESCE(e.now_usd > 1.05 * e.before_usd, FALSE)
         THEN 'Above limit' ELSE 'Within limit' END
        || ' · ≤30 days ' || usd_text(COALESCE(e.critical_usd, 0))
        || ' · ' || delta_pct(COALESCE(e.now_usd, 0), COALESCE(e.before_usd, 0), strftime(d.prior_date, '%d %b'))
        AS NearExpiryDetail,
    status_color(COALESCE(e.critical_usd, 0) > 25000 OR COALESCE(e.now_usd > 1.05 * e.before_usd, FALSE))
        AS NearExpiryColor,
    -- FEFO compliance: shipped packs picked first-expired-first-out, latest month (target >= 95%)
    ROUND(f.now_pct, 1) AS FEFOCompliancePct,
    pct_text(f.now_pct) AS FEFOComplianceText,
    CASE WHEN f.now_pct IS NULL THEN 'No shipments in ' || strftime(d.latest_month, '%b %Y')
         ELSE CASE WHEN f.now_pct < 95 THEN 'Below 95% target' ELSE 'Meets 95% target' END
              || ' · ' || strftime(d.latest_month, '%b %Y') || ' · '
              || delta_pts(f.now_pct, f.before_pct, strftime(d.prior_month, '%b')) END
        AS FEFOComplianceDetail,
    status_color(f.now_pct < 95) AS FEFOComplianceColor,
    -- Replenishment OTIF: plant-to-warehouse lines on time and in full, last 3 months (target >= 96%)
    ROUND(o.now_pct, 1) AS ReplenishmentOTIFPct,
    pct_text(o.now_pct) AS ReplenishmentOTIFText,
    CASE WHEN o.now_pct IS NULL THEN 'No deliveries in the last 3 months'
         ELSE CASE WHEN o.now_pct < 96 THEN 'Below 96% target' ELSE 'Meets 96% target' END
              || ' · ' || strftime(d.latest_month - INTERVAL 2 MONTH, '%b') || '-' || strftime(d.latest_month, '%b %Y')
              || ', ' || o.now_lines || ' deliveries · '
              || delta_pts(o.now_pct, o.before_pct, 'prior 3 months') END
        AS ReplenishmentOTIFDetail,
    status_color(o.now_pct < 96) AS ReplenishmentOTIFColor
FROM scope_grid AS g
CROSS JOIN report_dates AS d
LEFT JOIN stock AS s USING (WarehouseScope, ColdChainScope)
LEFT JOIN expiry AS e USING (WarehouseScope, ColdChainScope)
LEFT JOIN fefo AS f USING (WarehouseScope, ColdChainScope)
LEFT JOIN otif AS o USING (WarehouseScope, ColdChainScope);

-- ---------------------------------------------------------------- visual 5: stock status by warehouse (100% stacked bar)
-- Compares warehouses, so only the cold-chain slicer filters it (no WarehouseScope column).
CREATE OR REPLACE TABLE gold.powerbi.ier_stock_status_by_warehouse AS
WITH statuses AS (
    SELECT * FROM (VALUES ('Stockout', 1, '#7F1D1D'), ('Low Stock - Stockout Risk', 2, '#B91C1C'),
                          ('Normal', 3, '#94A3B8'), ('Overstock', 4, '#1E3A8A')) AS t(StockStatus, StatusSort, StatusColor)
),
counts AS (
    SELECT ColdChainScope, WarehouseName, StockStatusFlag AS StockStatus, COUNT(*) AS Positions
    FROM scoped_positions, report_dates AS d
    WHERE SnapshotDate = d.latest_date AND WarehouseScope <> 'All warehouses'
    GROUP BY ALL
),
grid AS (
    SELECT c.ColdChainScope, w.WarehouseScope AS Warehouse, s.*
    FROM gold.powerbi.ier_filter_cold_chain AS c, gold.powerbi.ier_filter_warehouse AS w, statuses AS s
    WHERE w.WarehouseScope <> 'All warehouses'
),
shares AS (
    SELECT g.*, COALESCE(n.Positions, 0) AS Positions,
        ROUND(100.0 * COALESCE(n.Positions, 0) / NULLIF(SUM(n.Positions) OVER w_stock_status, 0), 1) AS SharePct,
        ROUND(100.0 * SUM(CASE WHEN g.StatusSort <= 2 THEN n.Positions ELSE 0 END) OVER w_stock_status
              / NULLIF(SUM(n.Positions) OVER w_stock_status, 0), 1) AS WarehouseStockoutRiskPct
    FROM grid AS g
    LEFT JOIN counts AS n ON n.ColdChainScope = g.ColdChainScope AND n.WarehouseName = g.Warehouse
                         AND n.StockStatus = g.StockStatus
    WINDOW w_stock_status AS (PARTITION BY g.ColdChainScope, g.Warehouse)
),
worst AS (
    SELECT ColdChainScope, arg_max(Warehouse, WarehouseStockoutRiskPct) AS warehouse,
           MAX(WarehouseStockoutRiskPct) AS risk
    FROM shares GROUP BY ColdChainScope
)
SELECT s.*,
    CASE WHEN w.risk IS NULL THEN 'No stock positions on the latest day'
         ELSE w.warehouse || ' has the highest stockout risk: ' || pct_text(w.risk) || ' of its medicines' END AS Title
FROM shares AS s JOIN worst AS w USING (ColdChainScope);

-- ---------------------------------------------------------------- visual 6: near-expiry value by expiry bucket (bar)
CREATE OR REPLACE TABLE gold.powerbi.ier_expiry_value_by_bucket AS
WITH buckets AS (
    SELECT * FROM (VALUES ('<=30 Days Critical', '≤ 30 days', 1, '#B91C1C'),
                          ('31-60 Days Warning', '31-60 days', 2, '#B45309'),
                          ('61-90 Days Watch', '61-90 days', 3, '#64748B'))
        AS t(ExpiryRiskBucket, ExpiryBucket, BucketSort, BarColor)
),
sums AS (
    SELECT WarehouseScope, ColdChainScope, ExpiryRiskBucket,
           SUM(ValueAtCostUSD) AS value_usd, CAST(SUM(ClosingQuantityPacks) AS BIGINT) AS packs,
           COUNT(DISTINCT WarehouseLotID) FILTER (WHERE ClosingQuantityPacks > 0) AS lots
    FROM scoped_lots, report_dates AS d
    WHERE SnapshotDate = d.latest_date
    GROUP BY ALL
),
rows AS (
    SELECT g.WarehouseScope, g.ColdChainScope, b.ExpiryBucket, b.BucketSort, b.BarColor,
           ROUND(COALESCE(s.value_usd, 0), 2) AS AtRiskValueUSD,
           COALESCE(s.packs, 0) AS AtRiskPacks,
           COALESCE(s.lots, 0) AS Lots
    FROM scope_grid AS g
    CROSS JOIN buckets AS b
    LEFT JOIN sums AS s ON s.WarehouseScope = g.WarehouseScope AND s.ColdChainScope = g.ColdChainScope
                       AND s.ExpiryRiskBucket = b.ExpiryRiskBucket
)
SELECT r.*,
    CASE WHEN SUM(AtRiskValueUSD) OVER w_expiry_value = 0 THEN 'No stock expires within 90 days'
         ELSE usd_text(SUM(AtRiskValueUSD) OVER w_expiry_value) || ' of stock expires within 90 days, '
              || usd_text(SUM(CASE WHEN BucketSort = 1 THEN AtRiskValueUSD ELSE 0 END) OVER w_expiry_value) || ' within 30 days' END
        AS Title
FROM rows AS r
WINDOW w_expiry_value AS (PARTITION BY WarehouseScope, ColdChainScope);

-- ---------------------------------------------------------------- visual 7: FEFO and wastage, last 12 months (line + column)
CREATE OR REPLACE TABLE gold.powerbi.ier_fefo_wastage_trend AS
WITH months AS (
    SELECT CAST(unnest(generate_series(CAST(latest_month - INTERVAL 11 MONTH AS TIMESTAMP),
                                       CAST(latest_month AS TIMESTAMP), INTERVAL 1 MONTH)) AS DATE) AS MonthStart
    FROM report_dates
),
sums AS (
    SELECT WarehouseScope, ColdChainScope, CAST(date_trunc('month', SnapshotDate) AS DATE) AS MonthStart,
           CAST(SUM(ShippedQuantityPacks) AS BIGINT) AS shipped,
           CAST(SUM(ShippedQuantityPacks) FILTER (WHERE FEFOComplianceFlag) AS BIGINT) AS shipped_fefo,
           CAST(SUM(ExpiredQuantityPacks + DamagedQuantityPacks) AS BIGINT) AS wasted
    FROM scoped_lots
    GROUP BY ALL
),
rows AS (
    SELECT g.WarehouseScope, g.ColdChainScope, m.MonthStart,
        -- 'YYYY-MM' sorts in time order on its own; * marks a month that is not complete yet
        strftime(m.MonthStart, '%Y-%m') || CASE WHEN d.latest_date < last_day(m.MonthStart) THEN ' *' ELSE '' END
            AS MonthLabel,
        COALESCE(s.shipped, 0) AS ShippedPacks,
        ROUND(100.0 * s.shipped_fefo / NULLIF(s.shipped, 0), 1) AS FEFOCompliancePct,
        CAST(95 AS DOUBLE) AS FEFOTargetPct,
        COALESCE(s.wasted, 0) AS WastagePacks,
        ROUND(100.0 * s.wasted / NULLIF(s.shipped + s.wasted, 0), 2) AS WastageRatePct
    FROM scope_grid AS g
    CROSS JOIN months AS m
    CROSS JOIN report_dates AS d
    LEFT JOIN sums AS s ON s.WarehouseScope = g.WarehouseScope AND s.ColdChainScope = g.ColdChainScope
                       AND s.MonthStart = m.MonthStart
)
SELECT r.*,
    CASE WHEN COUNT(FEFOCompliancePct) OVER w_fefo_wastage = 0 THEN 'No shipments in the last 12 months'
         WHEN COUNT(*) FILTER (WHERE FEFOCompliancePct < 95) OVER w_fefo_wastage = 0
             THEN 'FEFO compliance met the 95% target in every month'
         ELSE 'FEFO compliance missed the 95% target in ' || COUNT(*) FILTER (WHERE FEFOCompliancePct < 95) OVER w_fefo_wastage
              || ' of the last 12 months' END AS Title
FROM rows AS r
WINDOW w_fefo_wastage AS (PARTITION BY WarehouseScope, ColdChainScope);

-- ---------------------------------------------------------------- visual 8: top 10 medicines by near-expiry value (bar)
CREATE OR REPLACE TABLE gold.powerbi.ier_top_near_expiry_medicines AS
WITH sums AS (
    SELECT WarehouseScope, ColdChainScope, GenericName AS Medicine, ANY_VALUE(DiseaseCategory) AS DiseaseCategory,
           ROUND(SUM(ValueAtCostUSD), 2) AS AtRiskValueUSD,
           ROUND(SUM(ValueAtCostUSD) FILTER (WHERE DaysToExpiry <= 30), 2) AS Critical30ValueUSD,
           CAST(SUM(ClosingQuantityPacks) AS BIGINT) AS AtRiskPacks,
           COUNT(DISTINCT WarehouseLotID) AS Lots
    FROM scoped_lots, report_dates AS d
    WHERE SnapshotDate = d.latest_date AND DaysToExpiry BETWEEN 1 AND 90 AND ClosingQuantityPacks > 0
    GROUP BY WarehouseScope, ColdChainScope, GenericName
),
ranked AS (
    SELECT *, CAST(ROW_NUMBER() OVER (PARTITION BY WarehouseScope, ColdChainScope
                                      ORDER BY AtRiskValueUSD DESC, Medicine) AS INTEGER) AS Rank
    FROM sums
)
SELECT r.WarehouseScope, r.ColdChainScope, r.Rank, r.Medicine, r.DiseaseCategory, r.AtRiskValueUSD,
       COALESCE(r.Critical30ValueUSD, 0) AS Critical30ValueUSD, r.AtRiskPacks, r.Lots,
       CASE WHEN COALESCE(r.Critical30ValueUSD, 0) > 0 THEN '#B91C1C' ELSE '#64748B' END AS BarColor,
       arg_min(r.Medicine, r.Rank) OVER w_top_near || ' holds the most near-expiry stock: '
           || usd_text(MAX(r.AtRiskValueUSD) OVER w_top_near) AS Title
FROM ranked AS r
WHERE r.Rank <= 10
WINDOW w_top_near AS (PARTITION BY r.WarehouseScope, r.ColdChainScope);

-- ---------------------------------------------------------------- detail page: positions to reorder (table)
CREATE OR REPLACE TABLE gold.powerbi.ier_attention_positions AS
SELECT
    p.WarehouseScope, p.ColdChainScope,
    p.WarehouseName AS Warehouse, p.GenericName AS Medicine, p.DiseaseCategory, p.ColdChain,
    p.StockStatusFlag AS StockStatus,
    p.ClosingPacks, p.SafetyStockPacks, p.ReorderPointPacks, p.MaxStockPacks,
    ROUND(p.DaysOfSupply, 1) AS DaysOfSupply,
    CAST(GREATEST(p.MaxStockPacks - p.ClosingPacks, 0) AS BIGINT) AS SuggestedOrderPacks,   -- refill up to max stock
    CASE WHEN p.StockStatusFlag = 'Stockout' THEN 1 ELSE 2 END AS PrioritySort
FROM scoped_positions AS p, report_dates AS d
WHERE p.SnapshotDate = d.latest_date
  AND p.StockStatusFlag IN ('Stockout', 'Low Stock - Stockout Risk');

-- ---------------------------------------------------------------- detail page: lots expiring within 30 days (table)
CREATE OR REPLACE TABLE gold.powerbi.ier_attention_lots AS
SELECT
    l.WarehouseScope, l.ColdChainScope,
    l.WarehouseName AS Warehouse, l.GenericName AS Medicine, l.ColdChain,
    l.WarehouseLotID, l.ProductionBatchID, l.ExpiryDate, l.DaysToExpiry,
    l.ClosingQuantityPacks AS ClosingPacks,
    ROUND(l.ValueAtCostUSD, 2) AS ValueAtCostUSD,
    l.StockStatusFlag AS PositionStockStatus,
    CASE WHEN l.ColdChain = 'Ambient' THEN 'Pick first (FEFO)'
         ELSE 'Transfer to a faster-moving hub' END AS SuggestedAction
FROM scoped_lots AS l, report_dates AS d
WHERE l.SnapshotDate = d.latest_date
  AND l.DaysToExpiry BETWEEN 1 AND 30
  AND l.ClosingQuantityPacks > 0;
