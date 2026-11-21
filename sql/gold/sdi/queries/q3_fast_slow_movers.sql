-- Q3 (base): Top-10 fast-moving and top-10 slow-moving medicines, with therapeutic
-- class and cold-chain flag. Velocity = packs sold per day over the latest 3 months.
WITH last_months AS (
    SELECT DISTINCT d.YearMonth
    FROM gold.fact_sales AS f
    JOIN gold.dim_sales_date AS d ON d.SalesDateKey = f.SalesDateKey
    WHERE d.SalesDateKey > 0  -- skip the 'Unknown' date member
    ORDER BY d.YearMonth DESC
    LIMIT 3
),
window_sales AS (
    SELECT m.MedicineID, SUM(f.QuantitySoldPacks) AS PacksSold
    FROM gold.fact_sales AS f
    JOIN gold.dim_sales_date AS d ON d.SalesDateKey = f.SalesDateKey
    JOIN gold.dim_medicine AS m ON m.MedicineKey = f.MedicineKey
    WHERE d.YearMonth IN (SELECT YearMonth FROM last_months)
    GROUP BY m.MedicineID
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
