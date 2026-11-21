-- Incremental fact load: Silver -> Gold.
-- Only rows that are not in Gold yet are inserted (data is appended, never reloaded).
-- SCD2 lookup: the medicine / hospital version that was valid on the sale date (or demand month).
-- Missing lookups go to the -1 member; validation counts them.

INSERT INTO gold.fact_sales
SELECT
    s.SalesTransactionID,
    COALESCE(sd.DateKey, -1),
    COALESCE(dd.DateKey, -1),
    COALESCE(ed.DateKey, -1),
    COALESCE(m.MedicineKey, -1),
    COALESCE(p.PharmacyKey, -1),
    COALESCE(h.HospitalKey, -1),
    COALESCE(j.SalesProfileKey, -1),
    s.PharmacyOrderID,
    s.PharmacyDeliveryID,
    s.WarehouseLotID,
    s.ProductionBatchID,
    s.QuantitySoldPacks,
    s.GrossSalesAmountUSD,
    s.DiscountAmountUSD,
    s.NetSalesAmountUSD,
    s.SalesTaxUSD,
    s.CostOfGoodsSoldUSD,
    s.GrossMarginUSD,
    s.ReturnedQuantityPacks,
    s.UnitRetailPriceUSD,
    s.DaysToExpiryAtSale,
    current_timestamp
FROM silver_db.silver.sales_transaction AS s
LEFT JOIN gold.dim_date AS sd ON sd.FullDate = s.SalesDate
LEFT JOIN gold.dim_date AS dd ON dd.FullDate = s.PharmacyDeliveryDate
LEFT JOIN gold.dim_date AS ed ON ed.FullDate = s.BatchExpiryDate
LEFT JOIN gold.dim_medicine AS m
  ON m.MedicineID = s.MedicineID
 AND s.SalesDate BETWEEN m.EffectiveFromDate AND m.EffectiveToDate
LEFT JOIN gold.dim_pharmacy AS p ON p.PharmacyID = s.PharmacyID
LEFT JOIN gold.dim_hospital AS h
  ON h.HospitalID = s.HospitalID
 AND s.SalesDate BETWEEN h.EffectiveFromDate AND h.EffectiveToDate
LEFT JOIN gold.junk_sales_profile AS j ON j.SalesProfileHash = s.SalesProfileHash
WHERE NOT EXISTS (
    SELECT 1 FROM gold.fact_sales AS f WHERE f.SalesTransactionID = s.SalesTransactionID
)
ORDER BY COALESCE(sd.DateKey, -1);  -- date-ordered inserts let DuckDB zone maps skip row groups by date

INSERT INTO gold.fact_hospital_demand
SELECT
    d.HospitalDemandRecordID,
    COALESCE(dm.DateKey, -1),
    COALESCE(h.HospitalKey, -1),
    COALESCE(m.MedicineKey, -1),
    COALESCE(p.PharmacyKey, -1),
    COALESCE(j.DemandStatusKey, -1),
    d.ForecastDemandPacks,
    d.RequestedQuantityPacks,
    d.ApprovedQuantityPacks,
    d.ReceivedQuantityPacks,
    d.EmergencyRequestQuantityPacks,
    d.DispensedQuantityPacks,
    d.ConsumedQuantityPacks,
    d.WastageQuantityPacks,
    d.UnfulfilledDemandPacks,
    d.StockoutDays,
    d.EstimatedDiseaseCases,
    d.DiseaseRelatedAdmissions,
    d.OutpatientEncounters,
    d.OpeningStockPacks,
    d.ClosingStockPacks,
    d.ServiceLevelPct,
    d.AverageLeadTimeDays,
    d.DemandTrendIndex,
    current_timestamp
FROM silver_db.silver.hospital_demand AS d
LEFT JOIN gold.dim_date AS dm ON dm.FullDate = d.DemandMonth
LEFT JOIN gold.dim_hospital AS h
  ON h.HospitalID = d.HospitalID
 AND d.DemandMonth BETWEEN h.EffectiveFromDate AND h.EffectiveToDate
LEFT JOIN gold.dim_medicine AS m
  ON m.MedicineID = d.MedicineID
 AND d.DemandMonth BETWEEN m.EffectiveFromDate AND m.EffectiveToDate
LEFT JOIN gold.dim_pharmacy AS p ON p.PharmacyID = d.HospitalPharmacyID
LEFT JOIN gold.junk_demand_status AS j ON j.DemandStatusHash = d.DemandStatusHash
WHERE NOT EXISTS (
    SELECT 1 FROM gold.fact_hospital_demand AS f
    WHERE f.HospitalDemandRecordID = d.HospitalDemandRecordID
)
ORDER BY COALESCE(dm.DateKey, -1);
