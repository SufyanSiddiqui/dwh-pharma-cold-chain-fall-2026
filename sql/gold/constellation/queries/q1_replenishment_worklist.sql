-- Q1: on the latest snapshot day, what does each warehouse need to do?
-- Positions, recommended order packs and stock value at risk by region, warehouse and action.
WITH latest AS (SELECT MAX(SnapshotDateKey) AS d FROM gold.main.fact_inventory_position)
SELECT l.Region,
       w.WarehouseName,
       j.Action,
       COUNT(*)                         AS positions,
       SUM(p.RecommendedOrderPacks)     AS recommended_order_packs,
       ROUND(SUM(p.StockValueUSD), 0)   AS stock_value_usd,
       ROUND(SUM(p.AtRiskValueUSD), 0)  AS at_risk_value_usd
FROM gold.main.fact_inventory_position AS p
JOIN latest ON p.SnapshotDateKey = latest.d
JOIN gold.main.dim_warehouse AS w ON w.WarehouseKey = p.WarehouseKey
JOIN gold.main.dim_location AS l ON l.LocationKey = w.LocationKey
JOIN gold.main.junk_replenishment_action AS j ON j.ReplenishmentActionKey = p.ReplenishmentActionKey
GROUP BY ALL
ORDER BY MIN(j.ActionPriority), l.Region, w.WarehouseName;
