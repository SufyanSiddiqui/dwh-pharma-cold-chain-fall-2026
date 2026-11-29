-- Power BI import views for the Phase 1 SDI dashboard (docs/design/phase1_sdi_powerbi_spec.md §4).
-- Run once on gold.duckdb while no DAG is writing. The views read the live tables,
-- so they never need re-running after Gold refreshes. In Power BI: Get data -> ODBC
-- (no SQL statement) -> Navigator -> tick the 8 views under schema powerbi -> Load.

CREATE SCHEMA IF NOT EXISTS gold.powerbi;

CREATE OR REPLACE VIEW gold.powerbi.Sales AS
SELECT SalesTransactionID, SalesDateKey, MedicineKey, PharmacyKey, SalesProfileKey,
       QuantitySoldPacks, ReturnedQuantityPacks,
       CAST(NetSalesAmountUSD AS DOUBLE)  AS NetSalesAmountUSD,
       CAST(GrossMarginUSD AS DOUBLE)     AS GrossMarginUSD,
       CAST(DiscountAmountUSD AS DOUBLE)  AS DiscountAmountUSD,
       timezone('UTC', _loaded_at)        AS LoadedAtUTC
FROM gold.main.fact_sales;

CREATE OR REPLACE VIEW gold.powerbi.Demand AS
SELECT HospitalDemandRecordID, DemandMonthKey, HospitalKey, MedicineKey,
       ForecastDemandPacks, RequestedQuantityPacks, ReceivedQuantityPacks,
       ConsumedQuantityPacks, UnfulfilledDemandPacks, StockoutDays
FROM gold.main.fact_hospital_demand;

CREATE OR REPLACE VIEW gold.powerbi."Date" AS
SELECT DateKey, FullDate, MonthStartDate, YearMonth, MonthNum, MonthName,
       YearQuarter, Year
FROM gold.main.dim_date
WHERE DateKey > 0
  AND FullDate <= (SELECT MAX(FullDate) FROM gold.main.dim_date
                   WHERE DateKey IN (SELECT SalesDateKey FROM gold.main.fact_sales
                                     UNION SELECT DemandMonthKey FROM gold.main.fact_hospital_demand));

CREATE OR REPLACE VIEW gold.powerbi.Medicine AS
SELECT MedicineKey, MedicineID, GenericName, FictionalBrandName, TherapeuticClass,
       DiseaseCategory, COALESCE(ColdChainFlag, FALSE) AS ColdChainFlag, ProductStatus,
       CAST(RecommendedRetailPriceUSD AS DOUBLE) AS RetailPriceUSD,
       CAST(WholesalePriceUSD AS DOUBLE)         AS WholesalePriceUSD,
       EffectiveFromDate, EffectiveToDate, IsCurrent
FROM gold.main.dim_medicine;

CREATE OR REPLACE VIEW gold.powerbi.Pharmacy AS
SELECT p.PharmacyKey, p.PharmacyName, p.PharmacyType,
       COALESCE(l.City, 'Unknown') AS City, COALESCE(l.State, 'Unknown') AS State,
       COALESCE(l.Region, 'Unknown') AS Region
FROM gold.main.dim_pharmacy AS p
LEFT JOIN gold.main.dim_location AS l ON l.LocationKey = p.LocationKey;

CREATE OR REPLACE VIEW gold.powerbi.Hospital AS
SELECT h.HospitalKey, h.HospitalID, h.HospitalName, h.HospitalType, h.LicensedBeds,
       h.IsCurrent, COALESCE(l.State, 'Unknown') AS State,
       COALESCE(l.Region, 'Unknown') AS Region
FROM gold.main.dim_hospital AS h
LEFT JOIN gold.main.dim_location AS l ON l.LocationKey = h.LocationKey;

CREATE OR REPLACE VIEW gold.powerbi.Channel AS
SELECT SalesProfileKey, ChannelGroup, SalesChannel, CustomerSegment, PayerType,
       PaymentMethod, ReturnFlag
FROM gold.main.junk_sales_profile;

CREATE OR REPLACE VIEW gold.powerbi.Region AS
SELECT DISTINCT COALESCE(Region, 'Unknown') AS Region FROM gold.main.dim_location
UNION
SELECT 'Unknown';
