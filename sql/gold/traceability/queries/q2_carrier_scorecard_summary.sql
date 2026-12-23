-- Q2 (summary table): same result as q2_carrier_scorecard.sql, read from agg_carrier_quarter.
SELECT
    YearQuarter,
    CarrierName,
    TransportMode,
    DeliveryLines,
    ROUND(100.0 * OtifLines / NULLIF(DeliveryLines, 0), 2)           AS OtifPct,
    ROUND(FreightCostUSD / NULLIF(ShippedPacks, 0), 3)               AS FreightCostPerPackUSD,
    ROUND(AvgTransitHours, 1)                                        AS AvgTransitHours,
    ROUND(1000.0 * ShockEvents / NULLIF(Readings, 0), 2)             AS ShockEventsPer1000Readings
FROM gold.agg_carrier_quarter
ORDER BY YearQuarter, CarrierName;
