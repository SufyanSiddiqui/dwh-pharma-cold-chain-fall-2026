-- Phase 1 Sales & Demand Intelligence (SDI) star schema in gold.duckdb.
-- gold.duckdb is attached AS gold, so every table is gold.<name>
-- (the same name works when you open gold.duckdb directly in DuckDB UI or Superset).
-- Key -1 is the "Unknown / Not applicable" member of every dimension.

-- ---------------------------------------------------------------- dimensions
CREATE TABLE IF NOT EXISTS gold.dim_date (
    DateKey        INTEGER PRIMARY KEY,   -- YYYYMMDD
    FullDate       DATE,
    DayOfMonth     SMALLINT,
    DayName        VARCHAR,
    DayOfWeekNum   SMALLINT,              -- ISO: 1 = Monday
    IsWeekend      BOOLEAN,
    WeekOfYear     SMALLINT,
    MonthNum       SMALLINT,
    MonthName      VARCHAR,
    YearMonth      VARCHAR,               -- e.g. 2024-03
    MonthStartDate DATE,
    QuarterNum     SMALLINT,
    QuarterName    VARCHAR,
    YearQuarter    VARCHAR,               -- e.g. 2024-Q1
    Year           SMALLINT
);

CREATE TABLE IF NOT EXISTS gold.dim_location (
    LocationKey INTEGER PRIMARY KEY,
    City        VARCHAR,
    State       VARCHAR,
    CountryCode VARCHAR,
    Region      VARCHAR
);

-- SCD1: attributes are overwritten in place
CREATE TABLE IF NOT EXISTS gold.dim_pharmacy (
    PharmacyKey  INTEGER PRIMARY KEY,
    PharmacyID   VARCHAR UNIQUE,
    PharmacyGLN  VARCHAR,
    PharmacyName VARCHAR,
    PharmacyType VARCHAR,
    LocationKey  INTEGER
);

-- SCD2 on LicensedBeds, ICUBeds, AverageOccupancyRatePct; other columns SCD1
CREATE TABLE IF NOT EXISTS gold.dim_hospital (
    HospitalKey             INTEGER PRIMARY KEY,
    HospitalID              VARCHAR,
    HospitalPharmacyID      VARCHAR,
    HospitalGLN             VARCHAR,
    HospitalName            VARCHAR,
    HospitalType            VARCHAR,
    TraumaLevel             VARCHAR,
    LicensedBeds            INTEGER,
    ICUBeds                 INTEGER,
    AverageOccupancyRatePct DECIMAL(5,2),
    CatchmentPopulation     INTEGER,
    LocationKey             INTEGER,
    EffectiveFromDate       DATE,
    EffectiveToDate         DATE,
    IsCurrent               BOOLEAN,
    UNIQUE (HospitalID, EffectiveFromDate)
);

-- SCD2 on prices, unit cost and ProductStatus; other columns SCD1
CREATE TABLE IF NOT EXISTS gold.dim_medicine (
    MedicineKey               INTEGER PRIMARY KEY,
    MedicineID                VARCHAR,
    GTIN14                    VARCHAR,
    GenericName               VARCHAR,
    FictionalBrandName        VARCHAR,
    TherapeuticClass          VARCHAR,
    DiseaseCategory           VARCHAR,
    ICD10Category             VARCHAR,
    ATCCode                   VARCHAR,
    DosageForm                VARCHAR,
    Strength                  VARCHAR,
    RouteOfAdministration     VARCHAR,
    PackSize                  SMALLINT,
    PrescriptionClass         VARCHAR,
    ControlledMedicineFlag    BOOLEAN,
    ColdChainFlag             BOOLEAN,
    UnitManufacturingCostUSD  DECIMAL(12,2),
    WholesalePriceUSD         DECIMAL(12,2),
    RecommendedRetailPriceUSD DECIMAL(12,2),
    ProductStatus             VARCHAR,
    EffectiveFromDate         DATE,
    EffectiveToDate           DATE,
    IsCurrent                 BOOLEAN,
    UNIQUE (MedicineID, EffectiveFromDate)
);

-- Junk dimension: low-cardinality flags/codes of a sale
CREATE TABLE IF NOT EXISTS gold.junk_sales_profile (
    SalesProfileKey          INTEGER PRIMARY KEY,
    SalesProfileHash         VARCHAR UNIQUE,
    ChannelGroup             VARCHAR,     -- Retail / Hospital / E-commerce
    SalesChannel             VARCHAR,
    PharmacyType             VARCHAR,
    CustomerSegment          VARCHAR,
    PayerType                VARCHAR,
    PaymentMethod            VARCHAR,
    PromotionCode            VARCHAR,
    PrescriptionRequiredFlag BOOLEAN,
    ReturnFlag               BOOLEAN,
    SaleStatus               VARCHAR,
    EcommerceDeliveryStatus  VARCHAR
);

-- Junk dimension: status codes of a hospital demand row
CREATE TABLE IF NOT EXISTS gold.junk_demand_status (
    DemandStatusKey         INTEGER PRIMARY KEY,
    DemandStatusHash        VARCHAR UNIQUE,
    MedicationRequestStatus VARCHAR,
    FormularyStatus         VARCHAR
);

-- ---------------------------------------------------------------- facts
-- Transaction fact: one row per sale
CREATE TABLE IF NOT EXISTS gold.fact_sales (
    SalesTransactionID    VARCHAR PRIMARY KEY,  -- degenerate dimension
    SalesDateKey          INTEGER NOT NULL,     -- role: sales date
    DeliveryDateKey       INTEGER NOT NULL,     -- role: delivery date
    ExpiryDateKey         INTEGER NOT NULL,     -- role: batch expiry date
    MedicineKey           INTEGER NOT NULL,
    PharmacyKey           INTEGER NOT NULL,
    HospitalKey           INTEGER NOT NULL,     -- -1 = not a hospital sale
    SalesProfileKey       INTEGER NOT NULL,
    PharmacyOrderID       VARCHAR,              -- degenerate
    PharmacyDeliveryID    VARCHAR,              -- degenerate
    WarehouseLotID        VARCHAR,              -- degenerate (Phase 3 traceability)
    ProductionBatchID     VARCHAR,              -- degenerate (Phase 3 traceability)
    QuantitySoldPacks     INTEGER,
    GrossSalesAmountUSD   DECIMAL(12,2),
    DiscountAmountUSD     DECIMAL(12,2),
    NetSalesAmountUSD     DECIMAL(12,2),
    SalesTaxUSD           DECIMAL(12,2),
    CostOfGoodsSoldUSD    DECIMAL(12,2),
    GrossMarginUSD        DECIMAL(12,2),
    ReturnedQuantityPacks INTEGER,
    UnitRetailPriceUSD    DECIMAL(10,2),        -- non-additive
    DaysToExpiryAtSale    INTEGER,              -- non-additive
    _loaded_at            TIMESTAMPTZ
);

-- Periodic snapshot fact: one row per hospital x medicine x month
CREATE TABLE IF NOT EXISTS gold.fact_hospital_demand (
    HospitalDemandRecordID        VARCHAR UNIQUE,  -- degenerate / lineage
    DemandMonthKey                INTEGER NOT NULL, -- role: demand month (month-start row)
    HospitalKey                   INTEGER NOT NULL,
    MedicineKey                   INTEGER NOT NULL,
    PharmacyKey                   INTEGER NOT NULL,
    DemandStatusKey               INTEGER NOT NULL,
    ForecastDemandPacks           INTEGER,
    RequestedQuantityPacks        INTEGER,
    ApprovedQuantityPacks         INTEGER,
    ReceivedQuantityPacks         INTEGER,
    EmergencyRequestQuantityPacks INTEGER,
    DispensedQuantityPacks        INTEGER,
    ConsumedQuantityPacks         INTEGER,
    WastageQuantityPacks          INTEGER,
    UnfulfilledDemandPacks        INTEGER,
    StockoutDays                  SMALLINT,
    EstimatedDiseaseCases         INTEGER,
    DiseaseRelatedAdmissions      INTEGER,
    OutpatientEncounters          INTEGER,
    OpeningStockPacks             INTEGER,         -- semi-additive
    ClosingStockPacks             INTEGER,         -- semi-additive
    ServiceLevelPct               DECIMAL(5,2),    -- non-additive
    AverageLeadTimeDays           DECIMAL(6,2),    -- non-additive
    DemandTrendIndex              DECIMAL(6,3),    -- non-additive
    _loaded_at                    TIMESTAMPTZ,
    PRIMARY KEY (DemandMonthKey, HospitalKey, MedicineKey)
);

-- ---------------------------------------------------------------- role-playing date views
CREATE OR REPLACE VIEW gold.dim_sales_date AS
    SELECT DateKey AS SalesDateKey, FullDate AS SalesFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

CREATE OR REPLACE VIEW gold.dim_delivery_date AS
    SELECT DateKey AS DeliveryDateKey, FullDate AS DeliveryFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

CREATE OR REPLACE VIEW gold.dim_expiry_date AS
    SELECT DateKey AS ExpiryDateKey, FullDate AS ExpiryFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

CREATE OR REPLACE VIEW gold.dim_demand_month AS
    SELECT DateKey AS DemandMonthKey, FullDate AS DemandMonthDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;
