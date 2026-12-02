-- Incremental dimension load: Silver -> Gold.
-- Silver keeps full history, so each run only ADDS new members/versions and
-- updates SCD1 columns. Existing surrogate keys never change, so facts stay valid.
-- New surrogate key = current max key + row number.

-- ---------------------------------------------------------------- unknown members (-1)
INSERT OR IGNORE INTO gold.dim_date (DateKey, DayName, MonthName, YearMonth, QuarterName, YearQuarter)
VALUES (-1, 'Unknown', 'Unknown', 'Unknown', 'Unknown', 'Unknown');
INSERT OR IGNORE INTO gold.dim_location (LocationKey, City, State, CountryCode, Region)
VALUES (-1, 'Unknown', 'Unknown', 'Unknown', 'Unknown');
INSERT OR IGNORE INTO gold.dim_pharmacy (PharmacyKey, PharmacyID, PharmacyName, PharmacyType, LocationKey)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', -1);
INSERT OR IGNORE INTO gold.dim_hospital (HospitalKey, HospitalID, HospitalName, HospitalType, TraumaLevel, LocationKey,
                                         EffectiveFromDate, EffectiveToDate, IsCurrent)
VALUES (-1, 'NOT_A_HOSPITAL', 'Not a hospital', 'Not a hospital', 'Not a hospital', -1,
        DATE '1900-01-01', DATE '9999-12-31', TRUE);
INSERT OR IGNORE INTO gold.dim_medicine (MedicineKey, MedicineID, GenericName, TherapeuticClass, DiseaseCategory,
                                         EffectiveFromDate, EffectiveToDate, IsCurrent)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', 'Unknown', DATE '1900-01-01', DATE '9999-12-31', TRUE);
INSERT OR IGNORE INTO gold.junk_sales_profile (SalesProfileKey, SalesProfileHash, ChannelGroup)
VALUES (-1, 'UNKNOWN', 'Unknown');
INSERT OR IGNORE INTO gold.junk_demand_status (DemandStatusKey, DemandStatusHash, MedicationRequestStatus, FormularyStatus)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown');

-- ---------------------------------------------------------------- dim_date (generated calendar 2023-2029, SCD0)
INSERT OR IGNORE INTO gold.dim_date
SELECT
    CAST(strftime(d, '%Y%m%d') AS INTEGER),
    d,
    day(d),
    dayname(d),
    isodow(d),
    isodow(d) IN (6, 7),
    weekofyear(d),
    month(d),
    monthname(d),
    strftime(d, '%Y-%m'),
    CAST(date_trunc('month', d) AS DATE),
    quarter(d),
    'Q' || quarter(d),
    year(d) || '-Q' || quarter(d),
    year(d)
FROM (SELECT CAST(range AS DATE) AS d
      FROM range(DATE '2023-01-01', DATE '2030-01-01', INTERVAL 1 DAY));

-- ---------------------------------------------------------------- dim_location (outrigger)
INSERT INTO gold.dim_location
SELECT
    (SELECT COALESCE(MAX(LocationKey), 0) FROM gold.dim_location WHERE LocationKey > 0)
        + ROW_NUMBER() OVER (ORDER BY s.CountryCode, s.State, s.City),
    s.City, s.State, s.CountryCode, s.Region
FROM silver_db.silver.location AS s
WHERE NOT EXISTS (
    SELECT 1 FROM gold.dim_location AS g
    WHERE g.City = s.City AND g.State = s.State AND g.CountryCode = s.CountryCode
);

UPDATE gold.dim_location AS g
SET Region = s.Region
FROM silver_db.silver.location AS s
WHERE g.City = s.City AND g.State = s.State AND g.CountryCode = s.CountryCode
  AND g.Region IS DISTINCT FROM s.Region;

-- ---------------------------------------------------------------- dim_pharmacy (SCD1)
INSERT INTO gold.dim_pharmacy (PharmacyKey, PharmacyID)
SELECT
    (SELECT COALESCE(MAX(PharmacyKey), 0) FROM gold.dim_pharmacy WHERE PharmacyKey > 0)
        + ROW_NUMBER() OVER (ORDER BY s.PharmacyID),
    s.PharmacyID
FROM silver_db.silver.pharmacy AS s
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_pharmacy AS g WHERE g.PharmacyID = s.PharmacyID);

-- SCD1: overwrite the descriptive columns with the latest Silver values
UPDATE gold.dim_pharmacy AS g
SET PharmacyGLN  = s.PharmacyGLN,
    PharmacyName = s.PharmacyName,
    PharmacyType = s.PharmacyType,
    LocationKey  = COALESCE(l.LocationKey, -1)
FROM silver_db.silver.pharmacy AS s
LEFT JOIN gold.dim_location AS l
  ON l.City = s.City AND l.State = s.State AND l.CountryCode = s.CountryCode
WHERE g.PharmacyID = s.PharmacyID;

-- ---------------------------------------------------------------- dim_medicine (SCD2)
-- A new version only when a tracked (SCD2) column changes.
CREATE OR REPLACE TEMP TABLE medicine_versions AS
WITH tracked AS (
    SELECT *,
        md5(concat_ws('|',
            COALESCE(CAST(UnitManufacturingCostUSD AS VARCHAR), '~'),
            COALESCE(CAST(WholesalePriceUSD AS VARCHAR), '~'),
            COALESCE(CAST(RecommendedRetailPriceUSD AS VARCHAR), '~'),
            COALESCE(ProductStatus, '~'))) AS scd2_hash
    FROM silver_db.silver.medicine
)
SELECT * EXCLUDE (prev_hash)
FROM (
    SELECT *, LAG(scd2_hash) OVER (PARTITION BY MedicineID ORDER BY EffectiveFromDate) AS prev_hash
    FROM tracked
)
WHERE prev_hash IS NULL OR prev_hash <> scd2_hash;

-- Column list is needed: Phase 2 adds more (SCD1) columns to dim_medicine
INSERT INTO gold.dim_medicine (MedicineKey, MedicineID, GTIN14, GenericName, FictionalBrandName, TherapeuticClass,
    DiseaseCategory, ICD10Category, ATCCode, DosageForm, Strength, RouteOfAdministration, PackSize,
    PrescriptionClass, ControlledMedicineFlag, ColdChainFlag, UnitManufacturingCostUSD, WholesalePriceUSD,
    RecommendedRetailPriceUSD, ProductStatus, EffectiveFromDate, EffectiveToDate, IsCurrent)
SELECT
    (SELECT COALESCE(MAX(MedicineKey), 0) FROM gold.dim_medicine WHERE MedicineKey > 0)
        + ROW_NUMBER() OVER (ORDER BY v.MedicineID, v.EffectiveFromDate),
    v.MedicineID, v.GTIN14, v.GenericName, v.FictionalBrandName, v.TherapeuticClass,
    v.DiseaseCategory, v.ICD10Category, v.ATCCode, v.DosageForm, v.Strength,
    v.RouteOfAdministration, v.PackSize, v.PrescriptionClass, v.ControlledMedicineFlag,
    v.ColdChainFlag, v.UnitManufacturingCostUSD, v.WholesalePriceUSD,
    v.RecommendedRetailPriceUSD, v.ProductStatus,
    v.EffectiveFromDate, DATE '9999-12-31', TRUE
FROM medicine_versions AS v
WHERE NOT EXISTS (
    SELECT 1 FROM gold.dim_medicine AS g
    WHERE g.MedicineID = v.MedicineID AND g.EffectiveFromDate = v.EffectiveFromDate
);

-- SCD1 columns: overwrite on every version with the latest Silver values
UPDATE gold.dim_medicine AS g
SET GTIN14 = s.GTIN14, GenericName = s.GenericName, FictionalBrandName = s.FictionalBrandName,
    TherapeuticClass = s.TherapeuticClass, DiseaseCategory = s.DiseaseCategory,
    ICD10Category = s.ICD10Category, ATCCode = s.ATCCode, DosageForm = s.DosageForm,
    Strength = s.Strength, RouteOfAdministration = s.RouteOfAdministration,
    PackSize = s.PackSize, PrescriptionClass = s.PrescriptionClass,
    ControlledMedicineFlag = s.ControlledMedicineFlag, ColdChainFlag = s.ColdChainFlag
FROM (
    SELECT * FROM silver_db.silver.medicine
    QUALIFY ROW_NUMBER() OVER (PARTITION BY MedicineID ORDER BY EffectiveFromDate DESC) = 1
) AS s
WHERE g.MedicineID = s.MedicineID;

-- Close older versions: EffectiveToDate = day before the next version starts
UPDATE gold.dim_medicine AS g
SET EffectiveToDate = n.to_date, IsCurrent = n.is_current
FROM (
    SELECT MedicineKey,
        COALESCE(CAST(LEAD(EffectiveFromDate) OVER w - INTERVAL 1 DAY AS DATE), DATE '9999-12-31') AS to_date,
        LEAD(EffectiveFromDate) OVER w IS NULL AS is_current
    FROM gold.dim_medicine
    WHERE MedicineKey <> -1
    WINDOW w AS (PARTITION BY MedicineID ORDER BY EffectiveFromDate)
) AS n
WHERE g.MedicineKey = n.MedicineKey
  AND (g.EffectiveToDate IS DISTINCT FROM n.to_date OR g.IsCurrent IS DISTINCT FROM n.is_current);

-- ---------------------------------------------------------------- dim_hospital (SCD2)
-- Silver keeps one observation per hospital per month; a new version starts
-- in the first month where beds / ICU beds / occupancy differ from the month before.
CREATE OR REPLACE TEMP TABLE hospital_versions AS
WITH tracked AS (
    SELECT *,
        md5(concat_ws('|',
            COALESCE(CAST(LicensedBeds AS VARCHAR), '~'),
            COALESCE(CAST(ICUBeds AS VARCHAR), '~'),
            COALESCE(CAST(AverageOccupancyRatePct AS VARCHAR), '~'))) AS scd2_hash
    FROM silver_db.silver.hospital_observation
)
SELECT * EXCLUDE (prev_hash)
FROM (
    SELECT *, LAG(scd2_hash) OVER (PARTITION BY HospitalID ORDER BY ObservedMonth) AS prev_hash
    FROM tracked
)
WHERE prev_hash IS NULL OR prev_hash <> scd2_hash;

INSERT INTO gold.dim_hospital
SELECT
    (SELECT COALESCE(MAX(HospitalKey), 0) FROM gold.dim_hospital WHERE HospitalKey > 0)
        + ROW_NUMBER() OVER (ORDER BY v.HospitalID, v.ObservedMonth),
    v.HospitalID, v.HospitalPharmacyID, v.HospitalGLN, v.HospitalName, v.HospitalType,
    v.TraumaLevel, v.LicensedBeds, v.ICUBeds, v.AverageOccupancyRatePct,
    v.CatchmentPopulation, COALESCE(l.LocationKey, -1),
    v.ObservedMonth, DATE '9999-12-31', TRUE
FROM hospital_versions AS v
LEFT JOIN gold.dim_location AS l
  ON l.City = v.City AND l.State = v.State AND l.CountryCode = v.CountryCode
WHERE NOT EXISTS (
    SELECT 1 FROM gold.dim_hospital AS g
    WHERE g.HospitalID = v.HospitalID AND g.EffectiveFromDate = v.ObservedMonth
);

UPDATE gold.dim_hospital AS g
SET HospitalPharmacyID = s.HospitalPharmacyID, HospitalGLN = s.HospitalGLN,
    HospitalName = s.HospitalName, HospitalType = s.HospitalType,
    TraumaLevel = s.TraumaLevel, CatchmentPopulation = s.CatchmentPopulation,
    LocationKey = COALESCE(l.LocationKey, -1)
FROM (
    SELECT * FROM silver_db.silver.hospital_observation
    QUALIFY ROW_NUMBER() OVER (PARTITION BY HospitalID ORDER BY ObservedMonth DESC) = 1
) AS s
LEFT JOIN gold.dim_location AS l
  ON l.City = s.City AND l.State = s.State AND l.CountryCode = s.CountryCode
WHERE g.HospitalID = s.HospitalID;

UPDATE gold.dim_hospital AS g
SET EffectiveToDate = n.to_date, IsCurrent = n.is_current
FROM (
    SELECT HospitalKey,
        COALESCE(CAST(LEAD(EffectiveFromDate) OVER w - INTERVAL 1 DAY AS DATE), DATE '9999-12-31') AS to_date,
        LEAD(EffectiveFromDate) OVER w IS NULL AS is_current
    FROM gold.dim_hospital
    WHERE HospitalKey <> -1
    WINDOW w AS (PARTITION BY HospitalID ORDER BY EffectiveFromDate)
) AS n
WHERE g.HospitalKey = n.HospitalKey
  AND (g.EffectiveToDate IS DISTINCT FROM n.to_date OR g.IsCurrent IS DISTINCT FROM n.is_current);

-- ---------------------------------------------------------------- junk dimensions
INSERT INTO gold.junk_sales_profile
SELECT
    (SELECT COALESCE(MAX(SalesProfileKey), 0) FROM gold.junk_sales_profile WHERE SalesProfileKey > 0)
        + ROW_NUMBER() OVER (ORDER BY s.SalesProfileHash),
    s.SalesProfileHash, s.ChannelGroup, s.SalesChannel, s.PharmacyType, s.CustomerSegment,
    s.PayerType, s.PaymentMethod, s.PromotionCode, s.PrescriptionRequiredFlag,
    s.ReturnFlag, s.SaleStatus, s.EcommerceDeliveryStatus
FROM silver_db.silver.sales_profile AS s
WHERE NOT EXISTS (
    SELECT 1 FROM gold.junk_sales_profile AS g WHERE g.SalesProfileHash = s.SalesProfileHash
);

INSERT INTO gold.junk_demand_status
SELECT
    (SELECT COALESCE(MAX(DemandStatusKey), 0) FROM gold.junk_demand_status WHERE DemandStatusKey > 0)
        + ROW_NUMBER() OVER (ORDER BY s.DemandStatusHash),
    s.DemandStatusHash, s.MedicationRequestStatus, s.FormularyStatus
FROM silver_db.silver.demand_status AS s
WHERE NOT EXISTS (
    SELECT 1 FROM gold.junk_demand_status AS g WHERE g.DemandStatusHash = s.DemandStatusHash
);
