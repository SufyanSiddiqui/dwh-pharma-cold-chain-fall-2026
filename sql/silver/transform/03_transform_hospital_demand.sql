CREATE OR REPLACE TEMP TABLE demand_assessed AS
WITH parsed AS (
    SELECT
        *,
        NULLIF(TRIM("HospitalDemandRecordID"), '') AS demand_record_id,
        TRY_CAST(NULLIF(TRIM("DemandMonth"), '') AS DATE) AS demand_month,
        NULLIF(TRIM("HospitalID"), '') AS hospital_id,
        NULLIF(TRIM("HospitalGLN"), '') AS hospital_gln,
        NULLIF(TRIM("HospitalName"), '') AS hospital_name,
        NULLIF(TRIM("HospitalType"), '') AS hospital_type,
        NULLIF(TRIM("HospitalPharmacyID"), '') AS hospital_pharmacy_id,
        NULLIF(TRIM("City"), '') AS hospital_city,
        UPPER(NULLIF(TRIM("State"), '')) AS hospital_state,
        UPPER(NULLIF(TRIM("CountryCode"), '')) AS country_code,
        NULLIF(TRIM("TraumaLevel"), '') AS trauma_level,
        TRY_CAST(NULLIF(TRIM("LicensedBeds"), '') AS INTEGER) AS licensed_beds,
        TRY_CAST(NULLIF(TRIM("ICUBeds"), '') AS INTEGER) AS icu_beds,
        TRY_CAST(NULLIF(TRIM("AverageOccupancyRatePct"), '') AS DECIMAL(5,2)) AS occupancy_pct,
        TRY_CAST(NULLIF(TRIM("CatchmentPopulation"), '') AS INTEGER) AS catchment_population,
        NULLIF(TRIM("MedicineID"), '') AS medicine_id,
        TRY_CAST(NULLIF(TRIM("EstimatedDiseaseCases"), '') AS INTEGER) AS estimated_disease_cases,
        TRY_CAST(NULLIF(TRIM("DiseaseRelatedAdmissions"), '') AS INTEGER) AS disease_related_admissions,
        TRY_CAST(NULLIF(TRIM("OutpatientEncounters"), '') AS INTEGER) AS outpatient_encounters,
        TRY_CAST(NULLIF(TRIM("ForecastDemandPacks"), '') AS INTEGER) AS forecast_demand_packs,
        TRY_CAST(NULLIF(TRIM("RequestedQuantityPacks"), '') AS INTEGER) AS requested_quantity_packs,
        TRY_CAST(NULLIF(TRIM("ApprovedQuantityPacks"), '') AS INTEGER) AS approved_quantity_packs,
        TRY_CAST(NULLIF(TRIM("ReceivedQuantityPacks"), '') AS INTEGER) AS received_quantity_packs,
        TRY_CAST(NULLIF(TRIM("EmergencyRequestQuantityPacks"), '') AS INTEGER) AS emergency_request_quantity_packs,
        TRY_CAST(NULLIF(TRIM("OpeningStockPacks"), '') AS INTEGER) AS opening_stock_packs,
        TRY_CAST(NULLIF(TRIM("DispensedQuantityPacks"), '') AS INTEGER) AS dispensed_quantity_packs,
        TRY_CAST(NULLIF(TRIM("ConsumedQuantityPacks"), '') AS INTEGER) AS consumed_quantity_packs,
        TRY_CAST(NULLIF(TRIM("WastageQuantityPacks"), '') AS INTEGER) AS wastage_quantity_packs,
        TRY_CAST(NULLIF(TRIM("ClosingStockPacks"), '') AS INTEGER) AS closing_stock_packs,
        TRY_CAST(NULLIF(TRIM("UnfulfilledDemandPacks"), '') AS INTEGER) AS unfulfilled_demand_packs,
        TRY_CAST(NULLIF(TRIM("StockoutDays"), '') AS SMALLINT) AS stockout_days,
        TRY_CAST(NULLIF(TRIM("ServiceLevelPct"), '') AS DECIMAL(5,2)) AS service_level_pct,
        TRY_CAST(NULLIF(TRIM("AverageLeadTimeDays"), '') AS DECIMAL(6,2)) AS average_lead_time_days,
        TRY_CAST(NULLIF(TRIM("DemandTrendIndex"), '') AS DECIMAL(6,3)) AS demand_trend_index,
        NULLIF(TRIM("MedicationRequestStatus"), '') AS medication_request_status,
        NULLIF(TRIM("FormularyStatus"), '') AS formulary_status
    FROM bronze_source.bronze.hospital_demand
    WHERE "_source_batch_id" = getvariable('source_batch_id')
       -- retry rows from earlier batches that were only rejected because their medicine was not loaded yet
       OR "_source_ods_row_id" IN (
           SELECT held.source_ods_row_id
           FROM silver_db.silver.quarantine_rows AS held
           WHERE held.source_table = 'ods.hospital_demand'
             AND held.reason_codes = 'MEDICINE_NOT_FOUND'
             AND held.source_batch_id <> getvariable('source_batch_id')
       )
),
assessed AS (
    SELECT *,
        CONCAT_WS('|',
            CASE WHEN demand_record_id IS NULL THEN 'HOSPITAL_DEMAND_RECORD_ID_REQUIRED' END,
            CASE WHEN demand_month IS NULL OR EXTRACT(DAY FROM demand_month) <> 1 THEN 'DEMAND_MONTH_INVALID' END,
            CASE WHEN hospital_id IS NULL THEN 'HOSPITAL_ID_REQUIRED' END,
            CASE WHEN hospital_pharmacy_id IS NULL THEN 'HOSPITAL_PHARMACY_ID_REQUIRED' END,
            CASE WHEN hospital_city IS NULL THEN 'HOSPITAL_CITY_REQUIRED' END,
            CASE WHEN hospital_state IS NULL THEN 'HOSPITAL_STATE_REQUIRED' END,
            CASE WHEN medicine_id IS NULL THEN 'MEDICINE_ID_REQUIRED' END,
            CASE WHEN medicine_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.medicine AS medicine
                WHERE medicine."MedicineID" = parsed.medicine_id
            ) THEN 'MEDICINE_NOT_FOUND' END,
            CASE WHEN NULLIF(TRIM("LicensedBeds"), '') IS NOT NULL AND licensed_beds IS NULL THEN 'LICENSED_BEDS_INVALID' END,
            CASE WHEN NULLIF(TRIM("ICUBeds"), '') IS NOT NULL AND icu_beds IS NULL THEN 'ICU_BEDS_INVALID' END,
            CASE WHEN NULLIF(TRIM("AverageOccupancyRatePct"), '') IS NOT NULL AND occupancy_pct IS NULL THEN 'OCCUPANCY_INVALID' END,
            CASE WHEN NULLIF(TRIM("CatchmentPopulation"), '') IS NOT NULL AND catchment_population IS NULL THEN 'CATCHMENT_POPULATION_INVALID' END,
            CASE WHEN NULLIF(TRIM("EstimatedDiseaseCases"), '') IS NOT NULL AND estimated_disease_cases IS NULL THEN 'ESTIMATED_CASES_INVALID' END,
            CASE WHEN NULLIF(TRIM("DiseaseRelatedAdmissions"), '') IS NOT NULL AND disease_related_admissions IS NULL THEN 'DISEASE_ADMISSIONS_INVALID' END,
            CASE WHEN NULLIF(TRIM("OutpatientEncounters"), '') IS NOT NULL AND outpatient_encounters IS NULL THEN 'OUTPATIENT_ENCOUNTERS_INVALID' END,
            CASE WHEN forecast_demand_packs IS NULL THEN 'FORECAST_DEMAND_INVALID' END,
            CASE WHEN requested_quantity_packs IS NULL THEN 'REQUESTED_QUANTITY_INVALID' END,
            CASE WHEN approved_quantity_packs IS NULL THEN 'APPROVED_QUANTITY_INVALID' END,
            CASE WHEN received_quantity_packs IS NULL THEN 'RECEIVED_QUANTITY_INVALID' END,
            CASE WHEN emergency_request_quantity_packs IS NULL THEN 'EMERGENCY_REQUEST_INVALID' END,
            CASE WHEN opening_stock_packs IS NULL THEN 'OPENING_STOCK_INVALID' END,
            CASE WHEN dispensed_quantity_packs IS NULL THEN 'DISPENSED_QUANTITY_INVALID' END,
            CASE WHEN consumed_quantity_packs IS NULL THEN 'CONSUMED_QUANTITY_INVALID' END,
            CASE WHEN wastage_quantity_packs IS NULL THEN 'WASTAGE_QUANTITY_INVALID' END,
            CASE WHEN closing_stock_packs IS NULL THEN 'CLOSING_STOCK_INVALID' END,
            CASE WHEN unfulfilled_demand_packs IS NULL THEN 'UNFULFILLED_DEMAND_INVALID' END,
            CASE WHEN stockout_days IS NULL THEN 'STOCKOUT_DAYS_INVALID' END,
            CASE WHEN NULLIF(TRIM("ServiceLevelPct"), '') IS NOT NULL AND service_level_pct IS NULL THEN 'SERVICE_LEVEL_INVALID' END,
            CASE WHEN NULLIF(TRIM("AverageLeadTimeDays"), '') IS NOT NULL AND average_lead_time_days IS NULL THEN 'AVERAGE_LEAD_TIME_INVALID' END,
            CASE WHEN NULLIF(TRIM("DemandTrendIndex"), '') IS NOT NULL AND demand_trend_index IS NULL THEN 'DEMAND_TREND_INVALID' END,
            CASE WHEN forecast_demand_packs < 0 OR requested_quantity_packs < 0
                   OR approved_quantity_packs < 0 OR received_quantity_packs < 0
                   OR emergency_request_quantity_packs < 0 OR opening_stock_packs < 0
                   OR dispensed_quantity_packs < 0 OR consumed_quantity_packs < 0
                   OR wastage_quantity_packs < 0 OR closing_stock_packs < 0
                   OR unfulfilled_demand_packs < 0 THEN 'NEGATIVE_DEMAND_QUANTITY' END,
            CASE WHEN requested_quantity_packs IS NOT NULL
                   AND approved_quantity_packs > requested_quantity_packs THEN 'APPROVED_EXCEEDS_REQUESTED' END,
            CASE WHEN stockout_days IS NOT NULL AND demand_month IS NOT NULL
                   AND (stockout_days < 0 OR stockout_days >
                       EXTRACT(DAY FROM (DATE_TRUNC('month', demand_month)
                           + INTERVAL '1 month' - INTERVAL '1 day')))
                 THEN 'STOCKOUT_DAYS_OUT_OF_RANGE' END
        ) AS reason_codes
    FROM parsed
)
SELECT * FROM assessed;

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT
    'ods.hospital_demand',
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    reason_codes,
    current_timestamp
FROM demand_assessed
WHERE reason_codes <> '';

CREATE OR REPLACE TEMP TABLE demand_ranked AS
SELECT
    *,
    ROW_NUMBER() OVER (
        PARTITION BY hospital_id, medicine_id, demand_month
        ORDER BY "_source_ingested_at" DESC, "_source_ods_row_id" DESC
    ) AS demand_rank
FROM demand_assessed
WHERE reason_codes = '';

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT
    'ods.hospital_demand',
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    'DUPLICATE_HOSPITAL_DEMAND_SUPERSEDED',
    current_timestamp
FROM demand_ranked
WHERE demand_rank > 1;

CREATE OR REPLACE TEMP TABLE demand_valid AS
SELECT *
FROM demand_ranked
WHERE demand_rank = 1;

-- rows that now pass are no longer quarantined
DELETE FROM silver_db.silver.quarantine_rows
WHERE source_table = 'ods.hospital_demand'
  AND source_ods_row_id IN (SELECT "_source_ods_row_id" FROM demand_valid);

INSERT INTO silver_db.silver.location
SELECT DISTINCT
    hospital_city,
    hospital_state,
    COALESCE(country_code, 'US'),
    CASE
        WHEN hospital_state IN ('CT','ME','MA','NH','RI','VT','NJ','NY','PA') THEN 'Northeast'
        WHEN hospital_state IN ('IL','IN','MI','OH','WI','IA','KS','MN','MO','NE','ND','SD') THEN 'Midwest'
        WHEN hospital_state IN ('DE','FL','GA','MD','NC','SC','VA','DC','WV','AL','KY','MS','TN','AR','LA','OK','TX') THEN 'South'
        WHEN hospital_state IN ('AZ','CO','ID','MT','NV','NM','UT','WY','AK','CA','HI','OR','WA') THEN 'West'
        ELSE 'Unknown'
    END
FROM demand_valid
WHERE hospital_city IS NOT NULL AND hospital_state IS NOT NULL
ON CONFLICT ("City", "State", "CountryCode") DO NOTHING;

INSERT INTO silver_db.silver.hospital_observation (
    "HospitalID", "ObservedMonth", "HospitalPharmacyID", "HospitalGLN",
    "HospitalName", "HospitalType", "TraumaLevel", "LicensedBeds",
    "ICUBeds", "AverageOccupancyRatePct", "CatchmentPopulation", "City",
    "State", "CountryCode", "_source_ods_row_id", "_source_batch_id",
    "_source_file", "_source_row_number", "_source_ingested_at"
)
SELECT
    hospital_id,
    demand_month,
    hospital_pharmacy_id,
    hospital_gln,
    hospital_name,
    hospital_type,
    COALESCE(trauma_level, 'Not designated'),
    licensed_beds,
    icu_beds,
    occupancy_pct,
    catchment_population,
    hospital_city,
    hospital_state,
    COALESCE(country_code, 'US'),
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    "_source_ingested_at"
FROM demand_valid
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY hospital_id, demand_month
    ORDER BY "_source_ingested_at" DESC, "_source_ods_row_id" DESC
) = 1
ON CONFLICT ("HospitalID", "ObservedMonth") DO UPDATE SET
    "HospitalPharmacyID" = EXCLUDED."HospitalPharmacyID",
    "HospitalGLN" = EXCLUDED."HospitalGLN",
    "HospitalName" = EXCLUDED."HospitalName",
    "HospitalType" = EXCLUDED."HospitalType",
    "TraumaLevel" = EXCLUDED."TraumaLevel",
    "LicensedBeds" = EXCLUDED."LicensedBeds",
    "ICUBeds" = EXCLUDED."ICUBeds",
    "AverageOccupancyRatePct" = EXCLUDED."AverageOccupancyRatePct",
    "CatchmentPopulation" = EXCLUDED."CatchmentPopulation",
    "City" = EXCLUDED."City",
    "State" = EXCLUDED."State",
    "CountryCode" = EXCLUDED."CountryCode",
    "_source_ods_row_id" = EXCLUDED."_source_ods_row_id",
    "_source_batch_id" = EXCLUDED."_source_batch_id",
    "_source_file" = EXCLUDED."_source_file",
    "_source_row_number" = EXCLUDED."_source_row_number",
    "_source_ingested_at" = EXCLUDED."_source_ingested_at";

INSERT INTO silver_db.silver.demand_status
SELECT DISTINCT
    MD5(CONCAT_WS(CHR(31),
        COALESCE(medication_request_status, 'Unknown'),
        COALESCE(formulary_status, 'Unknown')
    )),
    COALESCE(medication_request_status, 'Unknown'),
    COALESCE(formulary_status, 'Unknown')
FROM demand_valid
ON CONFLICT ("DemandStatusHash") DO NOTHING;

INSERT OR REPLACE INTO silver_db.silver.hospital_demand (
    "HospitalID", "MedicineID", "DemandMonth", "HospitalDemandRecordID",
    "HospitalPharmacyID", "DemandStatusHash", "EstimatedDiseaseCases",
    "DiseaseRelatedAdmissions", "OutpatientEncounters",
    "ForecastDemandPacks", "RequestedQuantityPacks", "ApprovedQuantityPacks",
    "ReceivedQuantityPacks", "EmergencyRequestQuantityPacks",
    "OpeningStockPacks", "DispensedQuantityPacks", "ConsumedQuantityPacks",
    "WastageQuantityPacks", "ClosingStockPacks", "UnfulfilledDemandPacks",
    "StockoutDays", "ServiceLevelPct", "AverageLeadTimeDays",
    "DemandTrendIndex", "_source_ods_row_id", "_source_batch_id",
    "_source_file", "_source_row_number", "_source_ingested_at"
)
SELECT
    hospital_id,
    medicine_id,
    demand_month,
    demand_record_id,
    hospital_pharmacy_id,
    MD5(CONCAT_WS(CHR(31),
        COALESCE(medication_request_status, 'Unknown'),
        COALESCE(formulary_status, 'Unknown')
    )),
    estimated_disease_cases,
    disease_related_admissions,
    outpatient_encounters,
    forecast_demand_packs,
    requested_quantity_packs,
    approved_quantity_packs,
    received_quantity_packs,
    emergency_request_quantity_packs,
    opening_stock_packs,
    dispensed_quantity_packs,
    consumed_quantity_packs,
    wastage_quantity_packs,
    closing_stock_packs,
    unfulfilled_demand_packs,
    stockout_days,
    service_level_pct,
    average_lead_time_days,
    demand_trend_index,
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    "_source_ingested_at"
FROM demand_valid;

INSERT INTO silver_db.silver.dq_warnings
SELECT
    'ods.hospital_demand',
    "_source_ods_row_id",
    "_source_batch_id",
    'HOSPITAL_STOCK_BALANCE',
    'Closing stock differs from opening + received - dispensed - wastage',
    current_timestamp
FROM demand_valid
WHERE closing_stock_packs <> (
    opening_stock_packs + received_quantity_packs
    - dispensed_quantity_packs - wastage_quantity_packs
)
ON CONFLICT (source_table, source_ods_row_id, warning_code) DO NOTHING;

INSERT INTO silver_db.silver.processed_bronze_batches
SELECT
    'ods.hospital_demand',
    getvariable('source_batch_id'),
    getvariable('silver_batch_id'),
    (SELECT COUNT(*) FROM bronze_source.bronze.hospital_demand
     WHERE "_source_batch_id" = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM demand_valid),
    (SELECT COUNT(*) FROM silver_db.silver.quarantine_rows
     WHERE source_table = 'ods.hospital_demand'
       AND source_batch_id = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM silver_db.silver.dq_warnings
     WHERE source_table = 'ods.hospital_demand'
       AND source_batch_id = getvariable('source_batch_id')),
    current_timestamp
ON CONFLICT (source_table, source_batch_id) DO NOTHING;
