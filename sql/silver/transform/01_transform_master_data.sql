CREATE OR REPLACE TEMP TABLE medicine_assessed AS
WITH parsed AS (
    SELECT
        *,
        NULLIF(TRIM("MedicineID"), '') AS medicine_id,
        NULLIF(TRIM("GTIN14"), '') AS gtin14,
        TRY_CAST(NULLIF(TRIM("PackSize"), '') AS SMALLINT) AS pack_size,
        CASE UPPER(NULLIF(TRIM("ControlledMedicineFlag"), ''))
            WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE
        END AS controlled_medicine_flag,
        CASE UPPER(NULLIF(TRIM("ColdChainFlag"), ''))
            WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE
        END AS cold_chain_flag,
        TRY_CAST(NULLIF(TRIM("StorageMinTempC"), '') AS DECIMAL(6,2)) AS storage_min_temp,
        TRY_CAST(NULLIF(TRIM("StorageMaxTempC"), '') AS DECIMAL(6,2)) AS storage_max_temp,
        TRY_CAST(NULLIF(TRIM("MaxHumidityPct"), '') AS DECIMAL(6,2)) AS max_humidity_pct,
        TRY_CAST(NULLIF(TRIM("ShelfLifeMonths"), '') AS SMALLINT) AS shelf_life_months,
        TRY_CAST(NULLIF(TRIM("MinimumRemainingShelfLifeDays"), '') AS INTEGER) AS minimum_remaining_shelf_life_days,
        TRY_CAST(NULLIF(TRIM("ManufacturingLeadTimeDays"), '') AS INTEGER) AS manufacturing_lead_time_days,
        TRY_CAST(NULLIF(TRIM("StandardBatchSizePacks"), '') AS INTEGER) AS standard_batch_size_packs,
        TRY_CAST(NULLIF(TRIM("SafetyStockDays"), '') AS INTEGER) AS safety_stock_days,
        TRY_CAST(NULLIF(TRIM("ReorderReviewCycleDays"), '') AS INTEGER) AS reorder_review_cycle_days,
        TRY_CAST(NULLIF(TRIM("UnitManufacturingCostUSD"), '') AS DECIMAL(12,2)) AS unit_manufacturing_cost,
        TRY_CAST(NULLIF(TRIM("WholesalePriceUSD"), '') AS DECIMAL(12,2)) AS wholesale_price,
        TRY_CAST(NULLIF(TRIM("RecommendedRetailPriceUSD"), '') AS DECIMAL(12,2)) AS recommended_retail_price,
        TRY_CAST(NULLIF(TRIM("EffectiveFromDate"), '') AS DATE) AS effective_from_date
    FROM bronze_source.bronze.master_data
    WHERE "_source_batch_id" = getvariable('source_batch_id')
),
assessed AS (
    SELECT *,
        CONCAT_WS('|',
            CASE WHEN medicine_id IS NULL THEN 'MEDICINE_ID_REQUIRED' END,
            CASE WHEN gtin14 IS NOT NULL AND LENGTH(gtin14) > 14 THEN 'GTIN14_INVALID_LENGTH' END,
            CASE WHEN NULLIF(TRIM("PackSize"), '') IS NOT NULL AND pack_size IS NULL THEN 'PACK_SIZE_INVALID' END,
            CASE WHEN NULLIF(TRIM("ControlledMedicineFlag"), '') IS NOT NULL AND controlled_medicine_flag IS NULL THEN 'CONTROLLED_FLAG_INVALID' END,
            CASE WHEN NULLIF(TRIM("ColdChainFlag"), '') IS NOT NULL AND cold_chain_flag IS NULL THEN 'COLD_CHAIN_FLAG_INVALID' END,
            CASE WHEN NULLIF(TRIM("StorageMinTempC"), '') IS NOT NULL AND storage_min_temp IS NULL THEN 'STORAGE_MIN_TEMP_INVALID' END,
            CASE WHEN NULLIF(TRIM("StorageMaxTempC"), '') IS NOT NULL AND storage_max_temp IS NULL THEN 'STORAGE_MAX_TEMP_INVALID' END,
            CASE WHEN NULLIF(TRIM("MaxHumidityPct"), '') IS NOT NULL AND max_humidity_pct IS NULL THEN 'MAX_HUMIDITY_INVALID' END,
            CASE WHEN NULLIF(TRIM("ShelfLifeMonths"), '') IS NOT NULL AND shelf_life_months IS NULL THEN 'SHELF_LIFE_INVALID' END,
            CASE WHEN NULLIF(TRIM("MinimumRemainingShelfLifeDays"), '') IS NOT NULL AND minimum_remaining_shelf_life_days IS NULL THEN 'MINIMUM_SHELF_LIFE_INVALID' END,
            CASE WHEN NULLIF(TRIM("ManufacturingLeadTimeDays"), '') IS NOT NULL AND manufacturing_lead_time_days IS NULL THEN 'MANUFACTURING_LEAD_TIME_INVALID' END,
            CASE WHEN NULLIF(TRIM("StandardBatchSizePacks"), '') IS NOT NULL AND standard_batch_size_packs IS NULL THEN 'STANDARD_BATCH_SIZE_INVALID' END,
            CASE WHEN NULLIF(TRIM("SafetyStockDays"), '') IS NOT NULL AND safety_stock_days IS NULL THEN 'SAFETY_STOCK_DAYS_INVALID' END,
            CASE WHEN NULLIF(TRIM("ReorderReviewCycleDays"), '') IS NOT NULL AND reorder_review_cycle_days IS NULL THEN 'REORDER_REVIEW_CYCLE_INVALID' END,
            CASE WHEN NULLIF(TRIM("UnitManufacturingCostUSD"), '') IS NOT NULL AND unit_manufacturing_cost IS NULL THEN 'UNIT_COST_INVALID' END,
            CASE WHEN NULLIF(TRIM("WholesalePriceUSD"), '') IS NOT NULL AND wholesale_price IS NULL THEN 'WHOLESALE_PRICE_INVALID' END,
            CASE WHEN NULLIF(TRIM("RecommendedRetailPriceUSD"), '') IS NOT NULL AND recommended_retail_price IS NULL THEN 'RETAIL_PRICE_INVALID' END,
            CASE WHEN effective_from_date IS NULL THEN 'EFFECTIVE_FROM_DATE_INVALID' END,
            CASE WHEN storage_min_temp IS NOT NULL AND storage_max_temp IS NOT NULL AND storage_min_temp > storage_max_temp THEN 'STORAGE_TEMPERATURE_RANGE_INVALID' END
        ) AS reason_codes
    FROM parsed
)
SELECT * FROM assessed;

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT
    'ods.master_data',
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    reason_codes,
    current_timestamp
FROM medicine_assessed
WHERE reason_codes <> '';

INSERT OR REPLACE INTO silver_db.silver.medicine (
    "MedicineID", "InternalSKU", "GTIN14", "GenericName", "FictionalBrandName",
    "DiseaseCategory", "ICD10Category", "ATCCode", "TherapeuticClass",
    "DosageForm", "Strength", "RouteOfAdministration", "PackSize",
    "BaseUnitOfMeasure", "PrescriptionClass", "ControlledMedicineFlag",
    "ColdChainFlag", "StorageMinTempC", "StorageMaxTempC", "MaxHumidityPct",
    "ShelfLifeMonths", "MinimumRemainingShelfLifeDays", "PrimarySupplierID",
    "PrimaryPlantID", "ManufacturingLeadTimeDays", "StandardBatchSizePacks",
    "SafetyStockDays", "ReorderReviewCycleDays", "UnitManufacturingCostUSD",
    "WholesalePriceUSD", "RecommendedRetailPriceUSD", "ProductStatus",
    "EffectiveFromDate", "SourceSystem", "_source_ods_row_id",
    "_source_batch_id", "_source_file", "_source_row_number",
    "_source_ingested_at"
)
SELECT
    medicine_id,
    NULLIF(TRIM("InternalSKU"), ''),
    gtin14,
    NULLIF(TRIM("GenericName"), ''),
    NULLIF(TRIM("FictionalBrandName"), ''),
    NULLIF(TRIM("DiseaseCategory"), ''),
    NULLIF(TRIM("ICD10Category"), ''),
    NULLIF(TRIM("ATCCode"), ''),
    NULLIF(TRIM("TherapeuticClass"), ''),
    NULLIF(TRIM("DosageForm"), ''),
    NULLIF(TRIM("Strength"), ''),
    NULLIF(TRIM("RouteOfAdministration"), ''),
    pack_size,
    NULLIF(TRIM("BaseUnitOfMeasure"), ''),
    NULLIF(TRIM("PrescriptionClass"), ''),
    controlled_medicine_flag,
    cold_chain_flag,
    storage_min_temp,
    storage_max_temp,
    max_humidity_pct,
    shelf_life_months,
    minimum_remaining_shelf_life_days,
    NULLIF(TRIM("PrimarySupplierID"), ''),
    NULLIF(TRIM("PrimaryPlantID"), ''),
    manufacturing_lead_time_days,
    standard_batch_size_packs,
    safety_stock_days,
    reorder_review_cycle_days,
    unit_manufacturing_cost,
    wholesale_price,
    recommended_retail_price,
    NULLIF(TRIM("ProductStatus"), ''),
    effective_from_date,
    NULLIF(TRIM("SourceSystem"), ''),
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    "_source_ingested_at"
FROM medicine_assessed
WHERE reason_codes = '';

INSERT INTO silver_db.silver.processed_bronze_batches
SELECT
    'ods.master_data',
    getvariable('source_batch_id'),
    getvariable('silver_batch_id'),
    COUNT(*),
    COUNT(*) FILTER (WHERE reason_codes = ''),
    COUNT(*) FILTER (WHERE reason_codes <> ''),
    0,
    current_timestamp
FROM medicine_assessed
ON CONFLICT (source_table, source_batch_id) DO NOTHING;
