-- Q2 (base): Carrier scorecard per quarter: OTIF %, freight cost per pack, transit hours
-- (delivery fact, Phase 2) next to transit shock events per 1,000 readings (exposure fact).
-- Two facts are summed separately and then joined on the shared keys (drill-across).
WITH delivery AS (
    SELECT d.YearQuarter, c.CarrierKey,
           COUNT(*)                                   AS DeliveryLines,
           COUNT(*) FILTER (WHERE j.OTIFFlag)         AS OtifLines,
           SUM(f.FreightCostUSD)                      AS FreightCostUSD,
           SUM(f.ShippedQuantityPacks)                AS ShippedPacks,
           AVG(f.TransitHours)                        AS AvgTransitHours
    FROM gold.fact_manufacturer_delivery AS f
    JOIN gold.dim_carrier AS c ON c.CarrierID = f.CarrierID
    JOIN gold.junk_shipment_profile AS j ON j.ShipmentProfileKey = f.ShipmentProfileKey
    JOIN gold.dim_date    AS d ON d.DateKey = f.ActualDeliveryDateKey
    GROUP BY d.YearQuarter, c.CarrierKey
),
transit AS (
    SELECT d.YearQuarter, f.CarrierKey,
           SUM(f.ReadingCount)    AS Readings,
           SUM(f.ShockEventCount) AS ShockEvents
    FROM gold.fact_thermal_exposure_hourly AS f
    JOIN gold.dim_date AS d ON d.DateKey = f.ExposureDateKey
    WHERE f.CarrierKey <> -1
    GROUP BY d.YearQuarter, f.CarrierKey
)
SELECT
    a.YearQuarter,
    c.CarrierName,
    c.TransportMode,
    a.DeliveryLines,
    ROUND(100.0 * a.OtifLines / NULLIF(a.DeliveryLines, 0), 2)     AS OtifPct,
    ROUND(a.FreightCostUSD / NULLIF(a.ShippedPacks, 0), 3)         AS FreightCostPerPackUSD,
    ROUND(a.AvgTransitHours, 1)                                    AS AvgTransitHours,
    ROUND(1000.0 * COALESCE(t.ShockEvents, 0) / NULLIF(t.Readings, 0), 2) AS ShockEventsPer1000Readings
FROM delivery AS a
JOIN gold.dim_carrier AS c ON c.CarrierKey = a.CarrierKey
LEFT JOIN transit     AS t ON t.CarrierKey = a.CarrierKey AND t.YearQuarter = a.YearQuarter
ORDER BY a.YearQuarter, c.CarrierName;
