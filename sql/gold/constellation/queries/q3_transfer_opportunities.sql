-- Q3: on the latest day, which short positions can be filled by moving stock from another warehouse
-- that holds more than 180 days of the same medicine, and how many packs could move?
WITH latest AS (SELECT MAX(SnapshotDateKey) AS d FROM gold.main.fact_inventory_position),
pos AS (
    SELECT p.*, m.MedicineID, m.GenericName, w.WarehouseName, j.Action
    FROM gold.main.fact_inventory_position AS p
    JOIN latest ON p.SnapshotDateKey = latest.d
    JOIN gold.main.dim_medicine AS m ON m.MedicineKey = p.MedicineKey
    JOIN gold.main.dim_warehouse AS w ON w.WarehouseKey = p.WarehouseKey
    JOIN gold.main.junk_replenishment_action AS j ON j.ReplenishmentActionKey = p.ReplenishmentActionKey
)
SELECT short.GenericName,
       short.WarehouseName                      AS to_warehouse,
       short.ClosingPacks                       AS to_closing_packs,
       short.RecommendedOrderPacks              AS packs_needed,
       spare.WarehouseName                      AS from_warehouse,
       spare.DaysOfSupply                       AS from_days_of_supply,
       -- what the spare warehouse can give and still keep 180 days of its own demand
       GREATEST(0, ROUND(spare.ClosingPacks - 180 * spare.AvgDailyDemandPacks)) AS packs_spare,
       LEAST(short.RecommendedOrderPacks, GREATEST(0, ROUND(spare.ClosingPacks - 180 * spare.AvgDailyDemandPacks))) AS packs_to_move
FROM pos AS short
JOIN pos AS spare
  ON spare.MedicineID = short.MedicineID AND spare.WarehouseKey <> short.WarehouseKey AND spare.DaysOfSupply > 180
WHERE short.Action = 'Transfer in'
ORDER BY packs_to_move DESC, short.GenericName;
