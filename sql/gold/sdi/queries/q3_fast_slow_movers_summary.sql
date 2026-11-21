-- Q3 (summary table): same result as q3_fast_slow_movers.sql, read from agg_sales_month.
WITH last_months AS (
    SELECT DISTINCT YearMonth FROM gold.agg_sales_month
    WHERE YearMonth <> 'Unknown'  -- skip the 'Unknown' date member
    ORDER BY YearMonth DESC LIMIT 3
),
window_sales AS (
    SELECT MedicineID, SUM(QuantitySoldPacks) AS PacksSold
    FROM gold.agg_sales_month
    WHERE YearMonth IN (SELECT YearMonth FROM last_months)
    GROUP BY MedicineID
),
velocity AS (  -- every current medicine, so a medicine with no sales ranks as the slowest
    SELECT cm.MedicineID, cm.GenericName, cm.TherapeuticClass, cm.ColdChainFlag,
           COALESCE(w.PacksSold, 0) AS PacksSold
    FROM gold.dim_medicine AS cm
    LEFT JOIN window_sales AS w ON w.MedicineID = cm.MedicineID
    WHERE cm.IsCurrent AND cm.MedicineKey > 0
),
ranked AS (
    SELECT *,
        ROUND(PacksSold / (SELECT COUNT(*) FROM gold.dim_date
                           WHERE YearMonth IN (SELECT YearMonth FROM last_months)), 2) AS PacksPerDay,
        RANK() OVER (ORDER BY PacksSold DESC) AS FastRank,
        RANK() OVER (ORDER BY PacksSold ASC)  AS SlowRank
    FROM velocity
)
SELECT
    CASE WHEN FastRank <= 10 THEN 'Fast' ELSE 'Slow' END AS Mover,
    GenericName, TherapeuticClass, ColdChainFlag, PacksSold, PacksPerDay, FastRank, SlowRank
FROM ranked
WHERE FastRank <= 10 OR SlowRank <= 10
ORDER BY FastRank;
