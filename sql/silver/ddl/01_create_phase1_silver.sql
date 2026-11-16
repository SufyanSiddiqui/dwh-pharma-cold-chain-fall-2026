CREATE SCHEMA IF NOT EXISTS silver_db.silver;
CREATE SCHEMA IF NOT EXISTS silver_db.metadata;

CREATE TABLE IF NOT EXISTS silver_db.silver.processed_bronze_batches (
    source_table VARCHAR NOT NULL,
    source_batch_id VARCHAR NOT NULL,
    silver_batch_id VARCHAR NOT NULL,
    rows_processed BIGINT NOT NULL,
    rows_valid BIGINT NOT NULL,
    rows_quarantined BIGINT NOT NULL,
    rows_with_warnings BIGINT NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (source_table, source_batch_id)
);

CREATE TABLE IF NOT EXISTS silver_db.silver.quarantine_rows (
    source_table VARCHAR NOT NULL,
    source_ods_row_id BIGINT NOT NULL,
    source_batch_id VARCHAR NOT NULL,
    source_file VARCHAR NOT NULL,
    source_row_number BIGINT NOT NULL,
    reason_codes VARCHAR NOT NULL,
    quarantined_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (source_table, source_ods_row_id)
);

CREATE TABLE IF NOT EXISTS silver_db.silver.dq_warnings (
    source_table VARCHAR NOT NULL,
    source_ods_row_id BIGINT NOT NULL,
    source_batch_id VARCHAR NOT NULL,
    warning_code VARCHAR NOT NULL,
    warning_detail VARCHAR NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (source_table, source_ods_row_id, warning_code)
);

CREATE TABLE IF NOT EXISTS silver_db.silver.medicine (
    "MedicineID" VARCHAR NOT NULL,
    "InternalSKU" VARCHAR,
    "GTIN14" VARCHAR(14),
    "GenericName" VARCHAR,
    "FictionalBrandName" VARCHAR,
    "DiseaseCategory" VARCHAR,
    "ICD10Category" VARCHAR,
    "ATCCode" VARCHAR,
    "TherapeuticClass" VARCHAR,
    "DosageForm" VARCHAR,
    "Strength" VARCHAR,
    "RouteOfAdministration" VARCHAR,
    "PackSize" SMALLINT,
    "BaseUnitOfMeasure" VARCHAR,
    "PrescriptionClass" VARCHAR,
    "ControlledMedicineFlag" BOOLEAN,
    "ColdChainFlag" BOOLEAN,
    "StorageMinTempC" DECIMAL(6,2),
    "StorageMaxTempC" DECIMAL(6,2),
    "MaxHumidityPct" DECIMAL(6,2),
    "ShelfLifeMonths" SMALLINT,
    "MinimumRemainingShelfLifeDays" INTEGER,
    "PrimarySupplierID" VARCHAR,
    "PrimaryPlantID" VARCHAR,
    "ManufacturingLeadTimeDays" INTEGER,
    "StandardBatchSizePacks" INTEGER,
    "SafetyStockDays" INTEGER,
    "ReorderReviewCycleDays" INTEGER,
    "UnitManufacturingCostUSD" DECIMAL(12,2),
    "WholesalePriceUSD" DECIMAL(12,2),
    "RecommendedRetailPriceUSD" DECIMAL(12,2),
    "ProductStatus" VARCHAR,
    "EffectiveFromDate" DATE NOT NULL,
    "SourceSystem" VARCHAR,
    "_source_ods_row_id" BIGINT NOT NULL,
    "_source_batch_id" VARCHAR NOT NULL,
    "_source_file" VARCHAR NOT NULL,
    "_source_row_number" BIGINT NOT NULL,
    "_source_ingested_at" TIMESTAMPTZ NOT NULL,
    PRIMARY KEY ("MedicineID", "EffectiveFromDate")
);

CREATE TABLE IF NOT EXISTS silver_db.silver.location (
    "City" VARCHAR NOT NULL,
    "State" VARCHAR NOT NULL,
    "CountryCode" VARCHAR NOT NULL,
    "Region" VARCHAR NOT NULL,
    PRIMARY KEY ("City", "State", "CountryCode")
);

CREATE TABLE IF NOT EXISTS silver_db.silver.pharmacy (
    "PharmacyID" VARCHAR PRIMARY KEY,
    "PharmacyGLN" VARCHAR(13),
    "PharmacyName" VARCHAR,
    "PharmacyType" VARCHAR,
    "City" VARCHAR NOT NULL,
    "State" VARCHAR NOT NULL,
    "CountryCode" VARCHAR NOT NULL,
    "_source_ods_row_id" BIGINT NOT NULL,
    "_source_batch_id" VARCHAR NOT NULL,
    "_source_file" VARCHAR NOT NULL,
    "_source_row_number" BIGINT NOT NULL,
    "_source_ingested_at" TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS silver_db.silver.hospital_observation (
    "HospitalID" VARCHAR NOT NULL,
    "ObservedMonth" DATE NOT NULL,
    "HospitalPharmacyID" VARCHAR NOT NULL,
    "HospitalGLN" VARCHAR(13),
    "HospitalName" VARCHAR,
    "HospitalType" VARCHAR,
    "TraumaLevel" VARCHAR NOT NULL,
    "LicensedBeds" INTEGER,
    "ICUBeds" INTEGER,
    "AverageOccupancyRatePct" DECIMAL(5,2),
    "CatchmentPopulation" INTEGER,
    "City" VARCHAR NOT NULL,
    "State" VARCHAR NOT NULL,
    "CountryCode" VARCHAR NOT NULL,
    "_source_ods_row_id" BIGINT NOT NULL,
    "_source_batch_id" VARCHAR NOT NULL,
    "_source_file" VARCHAR NOT NULL,
    "_source_row_number" BIGINT NOT NULL,
    "_source_ingested_at" TIMESTAMPTZ NOT NULL,
    PRIMARY KEY ("HospitalID", "ObservedMonth")
);

CREATE TABLE IF NOT EXISTS silver_db.silver.sales_profile (
    "SalesProfileHash" VARCHAR PRIMARY KEY,
    "ChannelGroup" VARCHAR NOT NULL,
    "SalesChannel" VARCHAR NOT NULL,
    "PharmacyType" VARCHAR NOT NULL,
    "CustomerSegment" VARCHAR NOT NULL,
    "PayerType" VARCHAR NOT NULL,
    "PaymentMethod" VARCHAR NOT NULL,
    "PromotionCode" VARCHAR NOT NULL,
    "PrescriptionRequiredFlag" BOOLEAN NOT NULL,
    "ReturnFlag" BOOLEAN NOT NULL,
    "SaleStatus" VARCHAR NOT NULL,
    "EcommerceDeliveryStatus" VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS silver_db.silver.demand_status (
    "DemandStatusHash" VARCHAR PRIMARY KEY,
    "MedicationRequestStatus" VARCHAR NOT NULL,
    "FormularyStatus" VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS silver_db.silver.sales_transaction (
    "SalesTransactionID" VARCHAR PRIMARY KEY,
    "SalesDate" DATE NOT NULL,
    "SalesTimestampUTC" TIMESTAMPTZ,
    "SalesProfileHash" VARCHAR NOT NULL,
    "PharmacyID" VARCHAR NOT NULL,
    "HospitalID" VARCHAR,
    "MedicineID" VARCHAR NOT NULL,
    "PharmacyOrderID" VARCHAR,
    "PharmacyDeliveryID" VARCHAR,
    "PharmacyDeliveryDate" DATE,
    "WarehouseLotID" VARCHAR,
    "ProductionBatchID" VARCHAR,
    "BatchExpiryDate" DATE,
    "DaysToExpiryAtSale" INTEGER,
    "QuantitySoldPacks" INTEGER NOT NULL,
    "GrossSalesAmountUSD" DECIMAL(12,2),
    "DiscountAmountUSD" DECIMAL(12,2),
    "NetSalesAmountUSD" DECIMAL(12,2),
    "SalesTaxUSD" DECIMAL(12,2),
    "CostOfGoodsSoldUSD" DECIMAL(12,2),
    "GrossMarginUSD" DECIMAL(12,2),
    "ReturnedQuantityPacks" INTEGER NOT NULL,
    "UnitRetailPriceUSD" DECIMAL(10,2) NOT NULL,
    "_source_ods_row_id" BIGINT NOT NULL,
    "_source_batch_id" VARCHAR NOT NULL,
    "_source_file" VARCHAR NOT NULL,
    "_source_row_number" BIGINT NOT NULL,
    "_source_ingested_at" TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS silver_db.silver.hospital_demand (
    "HospitalID" VARCHAR NOT NULL,
    "MedicineID" VARCHAR NOT NULL,
    "DemandMonth" DATE NOT NULL,
    "HospitalDemandRecordID" VARCHAR NOT NULL,
    "HospitalPharmacyID" VARCHAR NOT NULL,
    "DemandStatusHash" VARCHAR NOT NULL,
    "EstimatedDiseaseCases" INTEGER,
    "DiseaseRelatedAdmissions" INTEGER,
    "OutpatientEncounters" INTEGER,
    "ForecastDemandPacks" INTEGER NOT NULL,
    "RequestedQuantityPacks" INTEGER NOT NULL,
    "ApprovedQuantityPacks" INTEGER NOT NULL,
    "ReceivedQuantityPacks" INTEGER NOT NULL,
    "EmergencyRequestQuantityPacks" INTEGER NOT NULL,
    "OpeningStockPacks" INTEGER NOT NULL,
    "DispensedQuantityPacks" INTEGER NOT NULL,
    "ConsumedQuantityPacks" INTEGER NOT NULL,
    "WastageQuantityPacks" INTEGER NOT NULL,
    "ClosingStockPacks" INTEGER NOT NULL,
    "UnfulfilledDemandPacks" INTEGER NOT NULL,
    "StockoutDays" SMALLINT NOT NULL,
    "ServiceLevelPct" DECIMAL(5,2),
    "AverageLeadTimeDays" DECIMAL(6,2),
    "DemandTrendIndex" DECIMAL(6,3),
    "_source_ods_row_id" BIGINT NOT NULL,
    "_source_batch_id" VARCHAR NOT NULL,
    "_source_file" VARCHAR NOT NULL,
    "_source_row_number" BIGINT NOT NULL,
    "_source_ingested_at" TIMESTAMPTZ NOT NULL,
    PRIMARY KEY ("HospitalID", "MedicineID", "DemandMonth")
);
