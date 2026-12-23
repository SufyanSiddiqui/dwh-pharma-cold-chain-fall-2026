-- Q3 (summary table): same result as q3_lot_trace_exposure.sql, read from agg_lot_trace_warehouse.
SELECT
    WarehouseName,
    StorageClass,
    SUM(Lots)                  AS Lots,
    SUM(MonitoredLots)         AS MonitoredLots,
    ROUND(100.0 * SUM(MonitoredLots) / SUM(Lots), 1) AS MonitoringCoveragePct,
    SUM(LotsWithExcursion)     AS LotsWithExcursion,
    SUM(PacksInExcursionLots)  AS PacksInExcursionLots,
    SUM(PacksAlreadySold)      AS PacksAlreadySold
FROM gold.agg_lot_trace_warehouse
GROUP BY WarehouseName, StorageClass
ORDER BY WarehouseName, StorageClass;
