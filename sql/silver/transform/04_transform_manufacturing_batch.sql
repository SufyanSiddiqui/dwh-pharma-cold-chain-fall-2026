-- 02_manufacturing_data: one row per manufacturing order / production batch.
CREATE OR REPLACE TEMP TABLE batch_assessed AS
WITH parsed AS (
    SELECT
        *,
        NULLIF(TRIM("ManufacturingOrderID"), '') AS order_id,
        NULLIF(TRIM("ProductionBatchID"), '') AS batch_id,
        NULLIF(TRIM("MedicineID"), '') AS medicine_id,
        NULLIF(TRIM("PlantID"), '') AS plant_id,
        TRY_CAST(NULLIF(TRIM("OrderDate"), '') AS DATE) AS order_date,
        TRY_CAST(NULLIF(TRIM("PlannedStartDate"), '') AS DATE) AS planned_start_date,
        TRY_CAST(NULLIF(TRIM("PlannedCompletionDate"), '') AS DATE) AS planned_completion_date,
        TRY_CAST(NULLIF(TRIM("ActualStartDate"), '') AS DATE) AS actual_start_date,
        TRY_CAST(NULLIF(TRIM("ActualCompletionDate"), '') AS DATE) AS actual_completion_date,
        TRY_CAST(NULLIF(TRIM("QualitySampleDate"), '') AS DATE) AS quality_sample_date,
        TRY_CAST(NULLIF(TRIM("BatchReleaseDate"), '') AS DATE) AS batch_release_date,
        TRY_CAST(NULLIF(TRIM("ExpiryDate"), '') AS DATE) AS expiry_date,
        NULLIF(TRIM("DemandSignalSource"), '') AS demand_signal_source,
        NULLIF(TRIM("PlanningRunType"), '') AS planning_run_type,
        NULLIF(TRIM("ManufacturingPriority"), '') AS manufacturing_priority,
        NULLIF(TRIM("BatchStatus"), '') AS batch_status,
        NULLIF(TRIM("QualityTestStatus"), '') AS quality_test_status,
        NULLIF(TRIM("DelayReason"), '') AS delay_reason,
        NULLIF(TRIM("DeviationCategory"), '') AS deviation_category,
        CASE UPPER(NULLIF(TRIM("DeviationFlag"), ''))
            WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE
        END AS deviation_flag,
        TRY_CAST(NULLIF(TRIM("PlannedQuantityPacks"), '') AS INTEGER) AS planned_qty,
        TRY_CAST(NULLIF(TRIM("ActualQuantityPacks"), '') AS INTEGER) AS actual_qty,
        TRY_CAST(NULLIF(TRIM("ReleasedQuantityPacks"), '') AS INTEGER) AS released_qty,
        TRY_CAST(NULLIF(TRIM("RejectedQuantityPacks"), '') AS INTEGER) AS rejected_qty,
        TRY_CAST(NULLIF(TRIM("YieldPct"), '') AS DECIMAL(6,2)) AS yield_pct,
        TRY_CAST(NULLIF(TRIM("SetupHours"), '') AS DECIMAL(8,2)) AS setup_hours,
        TRY_CAST(NULLIF(TRIM("RunHours"), '') AS DECIMAL(8,2)) AS run_hours,
        TRY_CAST(NULLIF(TRIM("DowntimeHours"), '') AS DECIMAL(8,2)) AS downtime_hours,
        TRY_CAST(NULLIF(TRIM("DelayDays"), '') AS INTEGER) AS delay_days,
        TRY_CAST(NULLIF(TRIM("LaborCostUSD"), '') AS DECIMAL(14,2)) AS labor_cost,
        TRY_CAST(NULLIF(TRIM("MaterialCostUSD"), '') AS DECIMAL(14,2)) AS material_cost,
        TRY_CAST(NULLIF(TRIM("OverheadCostUSD"), '') AS DECIMAL(14,2)) AS overhead_cost,
        TRY_CAST(NULLIF(TRIM("TotalManufacturingCostUSD"), '') AS DECIMAL(14,2)) AS total_cost,
        TRY_CAST(NULLIF(TRIM("CostPerReleasedPackUSD"), '') AS DECIMAL(12,4)) AS cost_per_released_pack
    FROM bronze_source.bronze.manufacturing_batch
    WHERE "_source_batch_id" = getvariable('source_batch_id')
       -- retry rows from earlier batches that were only rejected because their medicine was not loaded yet
       OR "_source_ods_row_id" IN (
           SELECT held.source_ods_row_id
           FROM silver_db.silver.quarantine_rows AS held
           WHERE held.source_table = 'ods.manufacturing_batch'
             AND held.reason_codes = 'MEDICINE_NOT_FOUND'
             AND held.source_batch_id <> getvariable('source_batch_id')
       )
),
assessed AS (
    SELECT *,
        CONCAT_WS('|',
            CASE WHEN order_id IS NULL THEN 'MANUFACTURING_ORDER_ID_REQUIRED' END,
            CASE WHEN batch_id IS NULL THEN 'PRODUCTION_BATCH_ID_REQUIRED' END,
            CASE WHEN plant_id IS NULL THEN 'PLANT_ID_REQUIRED' END,
            CASE WHEN medicine_id IS NULL THEN 'MEDICINE_ID_REQUIRED' END,
            CASE WHEN medicine_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.medicine AS medicine
                WHERE medicine."MedicineID" = parsed.medicine_id
            ) THEN 'MEDICINE_NOT_FOUND' END,
            CASE WHEN actual_completion_date IS NULL THEN 'COMPLETION_DATE_INVALID' END,
            CASE WHEN expiry_date IS NULL THEN 'EXPIRY_DATE_INVALID' END,
            CASE WHEN (NULLIF(TRIM("OrderDate"), '') IS NOT NULL AND order_date IS NULL)
                   OR (NULLIF(TRIM("PlannedStartDate"), '') IS NOT NULL AND planned_start_date IS NULL)
                   OR (NULLIF(TRIM("PlannedCompletionDate"), '') IS NOT NULL AND planned_completion_date IS NULL)
                   OR (NULLIF(TRIM("ActualStartDate"), '') IS NOT NULL AND actual_start_date IS NULL)
                   OR (NULLIF(TRIM("QualitySampleDate"), '') IS NOT NULL AND quality_sample_date IS NULL)
                   OR (NULLIF(TRIM("BatchReleaseDate"), '') IS NOT NULL AND batch_release_date IS NULL)
                 THEN 'MILESTONE_DATE_INVALID' END,
            CASE WHEN expiry_date <= actual_completion_date THEN 'EXPIRY_BEFORE_COMPLETION' END,
            CASE WHEN planned_qty IS NULL OR actual_qty IS NULL OR released_qty IS NULL OR rejected_qty IS NULL
                 THEN 'QUANTITY_INVALID' END,
            CASE WHEN planned_qty < 0 OR actual_qty < 0 OR released_qty < 0 OR rejected_qty < 0
                 THEN 'NEGATIVE_BATCH_QUANTITY' END,
            CASE WHEN total_cost IS NULL THEN 'COST_INVALID' END,
            CASE WHEN labor_cost < 0 OR material_cost < 0 OR overhead_cost < 0 OR total_cost < 0
                   OR cost_per_released_pack < 0 THEN 'NEGATIVE_COST' END,
            CASE WHEN batch_status IS NULL OR quality_test_status IS NULL OR manufacturing_priority IS NULL
                   OR deviation_flag IS NULL THEN 'BATCH_STATUS_INVALID' END
        ) AS reason_codes
    FROM parsed
)
SELECT * FROM assessed;

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.manufacturing_batch', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number", reason_codes, current_timestamp
FROM batch_assessed
WHERE reason_codes <> '';

-- latest row per order wins; a production batch may belong to one order only
CREATE OR REPLACE TEMP TABLE batch_ranked AS
SELECT
    *,
    ROW_NUMBER() OVER (
        PARTITION BY order_id ORDER BY "_source_ingested_at" DESC, "_source_ods_row_id" DESC
    ) AS order_rank
FROM batch_assessed
WHERE reason_codes = '';

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.manufacturing_batch', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number", 'DUPLICATE_MANUFACTURING_ORDER_SUPERSEDED', current_timestamp
FROM batch_ranked
WHERE order_rank > 1;

CREATE OR REPLACE TEMP TABLE batch_checked AS
SELECT *,
    COUNT(*) OVER (PARTITION BY batch_id) > 1
    OR EXISTS (
        SELECT 1 FROM silver_db.silver.manufacturing_batch AS existing
        WHERE existing."ProductionBatchID" = batch_ranked.batch_id
          AND existing."ManufacturingOrderID" <> batch_ranked.order_id
    ) AS duplicate_batch
FROM batch_ranked
WHERE order_rank = 1;

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.manufacturing_batch', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number", 'DUPLICATE_BATCH_ORDER', current_timestamp
FROM batch_checked
WHERE duplicate_batch;

CREATE OR REPLACE TEMP TABLE batch_valid AS
SELECT *,
    MD5(CONCAT_WS(CHR(31), batch_status, quality_test_status, deviation_flag::VARCHAR, manufacturing_priority))
        AS batch_quality_hash
FROM batch_checked
WHERE NOT duplicate_batch;

-- rows that now pass are no longer quarantined
DELETE FROM silver_db.silver.quarantine_rows
WHERE source_table = 'ods.manufacturing_batch'
  AND source_ods_row_id IN (SELECT "_source_ods_row_id" FROM batch_valid);

-- plant names come with the shipments (03); here only make sure the plant exists
INSERT INTO silver_db.silver.plant ("PlantID")
SELECT DISTINCT plant_id FROM batch_valid
ON CONFLICT ("PlantID") DO NOTHING;

INSERT INTO silver_db.silver.batch_quality
SELECT DISTINCT batch_quality_hash, batch_status, quality_test_status, deviation_flag, manufacturing_priority
FROM batch_valid
ON CONFLICT ("BatchQualityHash") DO NOTHING;

INSERT OR REPLACE INTO silver_db.silver.manufacturing_batch
SELECT
    order_id, batch_id, medicine_id, plant_id, batch_quality_hash,
    order_date, planned_start_date, planned_completion_date, actual_start_date,
    actual_completion_date, quality_sample_date, batch_release_date, expiry_date,
    demand_signal_source, planning_run_type, delay_reason, deviation_category,
    planned_qty, actual_qty, released_qty, rejected_qty, yield_pct,
    setup_hours, run_hours, downtime_hours, delay_days,
    labor_cost, material_cost, overhead_cost, total_cost, cost_per_released_pack,
    "_source_ods_row_id", "_source_batch_id", "_source_file", "_source_row_number", "_source_ingested_at"
FROM batch_valid;

-- "Conditional pass" and "Failed" batches often do not add up; they are valid, so only warn
INSERT INTO silver_db.silver.dq_warnings
SELECT 'ods.manufacturing_batch', "_source_ods_row_id", "_source_batch_id", 'BATCH_QUANTITY_VARIANCE',
       'Released + rejected packs differ from actual packs', current_timestamp
FROM batch_valid
WHERE released_qty + rejected_qty <> actual_qty
ON CONFLICT (source_table, source_ods_row_id, warning_code) DO NOTHING;

INSERT INTO silver_db.silver.processed_bronze_batches
SELECT
    'ods.manufacturing_batch',
    getvariable('source_batch_id'),
    getvariable('silver_batch_id'),
    (SELECT COUNT(*) FROM bronze_source.bronze.manufacturing_batch
     WHERE "_source_batch_id" = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM batch_valid),
    (SELECT COUNT(*) FROM silver_db.silver.quarantine_rows
     WHERE source_table = 'ods.manufacturing_batch'
       AND source_batch_id = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM silver_db.silver.dq_warnings
     WHERE source_table = 'ods.manufacturing_batch'
       AND source_batch_id = getvariable('source_batch_id')),
    current_timestamp
ON CONFLICT (source_table, source_batch_id) DO NOTHING;
