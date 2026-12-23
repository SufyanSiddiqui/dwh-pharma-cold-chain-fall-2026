-- Q3 (base): Traceability and recall scope per warehouse and storage class:
-- how many lots sit in a zone with a logger (monitoring coverage), how many of those had an
-- excursion while stored, and how many of their packs were received and already sold on.
SELECT
    w.WarehouseName,
    j.StorageClass,
    COUNT(*)                                                         AS Lots,
    COUNT(*) FILTER (WHERE j.ExposureStatus <> 'Not monitored')      AS MonitoredLots,
    ROUND(100.0 * COUNT(*) FILTER (WHERE j.ExposureStatus <> 'Not monitored') / COUNT(*), 1) AS MonitoringCoveragePct,
    COUNT(*) FILTER (WHERE j.ExposureStatus = 'Monitored - excursion') AS LotsWithExcursion,
    SUM(f.ReceivedPacks) FILTER (WHERE j.ExposureStatus = 'Monitored - excursion') AS PacksInExcursionLots,
    SUM(f.SoldPacks)     FILTER (WHERE j.ExposureStatus = 'Monitored - excursion') AS PacksAlreadySold
FROM gold.fact_lot_trace AS f
JOIN gold.dim_warehouse    AS w ON w.WarehouseKey = f.WarehouseKey
JOIN gold.junk_trace_status AS j ON j.TraceStatusKey = f.TraceStatusKey
GROUP BY w.WarehouseName, j.StorageClass
ORDER BY w.WarehouseName, j.StorageClass;
