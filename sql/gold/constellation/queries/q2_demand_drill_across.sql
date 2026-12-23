-- Q2 (drill-across): by month and disease category, how does warehouse outbound compare with
-- pharmacy sales (Phase 1) and the hospital forecast (Phase 1)? Each fact is summed on its own
-- and joined on the conformed dim_date month and dim_medicine category, so no fact multiplies another.
WITH outbound AS (
    SELECT d.YearMonth, m.DiseaseCategory, SUM(p.ShippedPacks) AS outbound_packs,
           ROUND(SUM(p.ClosingPacks) FILTER (WHERE d.FullDate = last_day(d.FullDate)), 0) AS month_end_stock_packs
    FROM gold.main.fact_inventory_position AS p
    JOIN gold.main.dim_date AS d ON d.DateKey = p.SnapshotDateKey
    JOIN gold.main.dim_medicine AS m ON m.MedicineKey = p.MedicineKey
    GROUP BY ALL
),
sales AS (
    SELECT d.YearMonth, m.DiseaseCategory, SUM(s.QuantitySoldPacks) AS pharmacy_sold_packs
    FROM gold.main.fact_sales AS s
    JOIN gold.main.dim_date AS d ON d.DateKey = s.SalesDateKey
    JOIN gold.main.dim_medicine AS m ON m.MedicineKey = s.MedicineKey
    GROUP BY ALL
),
forecast AS (
    SELECT d.YearMonth, m.DiseaseCategory, SUM(h.ForecastDemandPacks) AS hospital_forecast_packs,
           SUM(h.UnfulfilledDemandPacks) AS hospital_unfulfilled_packs
    FROM gold.main.fact_hospital_demand AS h
    JOIN gold.main.dim_date AS d ON d.DateKey = h.DemandMonthKey
    JOIN gold.main.dim_medicine AS m ON m.MedicineKey = h.MedicineKey
    GROUP BY ALL
)
SELECT o.YearMonth, o.DiseaseCategory, o.outbound_packs, o.month_end_stock_packs,
       COALESCE(s.pharmacy_sold_packs, 0)        AS pharmacy_sold_packs,
       COALESCE(f.hospital_forecast_packs, 0)    AS hospital_forecast_packs,
       COALESCE(f.hospital_unfulfilled_packs, 0) AS hospital_unfulfilled_packs
FROM outbound AS o
LEFT JOIN sales AS s USING (YearMonth, DiseaseCategory)
LEFT JOIN forecast AS f USING (YearMonth, DiseaseCategory)
ORDER BY o.YearMonth, o.DiseaseCategory;
