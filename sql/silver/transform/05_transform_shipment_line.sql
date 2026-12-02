-- 03_manufacturer_delivery_data: one row per shipment line from a plant to a regional warehouse.
CREATE OR REPLACE TEMP TABLE shipment_assessed AS
WITH parsed AS (
    SELECT
        *,
        NULLIF(TRIM("ShipmentID"), '') AS shipment_id,
        TRY_CAST(NULLIF(TRIM("ShipmentLineNumber"), '') AS INTEGER) AS line_number,
        NULLIF(TRIM("SSCC18"), '') AS sscc18,
        NULLIF(TRIM("ManufacturingOrderID"), '') AS order_id,
        NULLIF(TRIM("ProductionBatchID"), '') AS batch_id,
        NULLIF(TRIM("MedicineID"), '') AS medicine_id,
        NULLIF(TRIM("OriginPlantID"), '') AS plant_id,
        NULLIF(TRIM("OriginPlantGLN"), '') AS plant_gln,
        NULLIF(TRIM("OriginPlantName"), '') AS plant_name,
        NULLIF(TRIM("DestinationWarehouseID"), '') AS warehouse_id,
        NULLIF(TRIM("DestinationWarehouseGLN"), '') AS warehouse_gln,
        NULLIF(TRIM("DestinationWarehouseName"), '') AS warehouse_name,
        NULLIF(TRIM("DestinationCity"), '') AS warehouse_city,
        UPPER(NULLIF(TRIM("DestinationState"), '')) AS warehouse_state,
        UPPER(NULLIF(TRIM("DestinationCountryCode"), '')) AS country_code,
        NULLIF(TRIM("CarrierID"), '') AS carrier_id,
        NULLIF(TRIM("CarrierName"), '') AS carrier_name,
        NULLIF(TRIM("TransportMode"), '') AS transport_mode,
        NULLIF(TRIM("ShipmentStatus"), '') AS shipment_status,
        NULLIF(TRIM("DeliveryExceptionReason"), '') AS exception_reason,
        TRY_CAST(NULLIF(TRIM("DispatchDate"), '') AS DATE) AS dispatch_date,
        TRY_CAST(NULLIF(TRIM("PromisedDeliveryDate"), '') AS DATE) AS promised_date,
        TRY_CAST(NULLIF(TRIM("ActualDeliveryDate"), '') AS DATE) AS delivery_date,
        TRY_CAST(NULLIF(TRIM("ShippedQuantityPacks"), '') AS INTEGER) AS shipped_qty,
        TRY_CAST(NULLIF(TRIM("ReceivedQuantityPacks"), '') AS INTEGER) AS received_qty,
        TRY_CAST(NULLIF(TRIM("DamagedQuantityPacks"), '') AS INTEGER) AS damaged_qty,
        TRY_CAST(NULLIF(TRIM("ShortQuantityPacks"), '') AS INTEGER) AS short_qty,
        TRY_CAST(NULLIF(TRIM("DistanceMiles"), '') AS DECIMAL(10,2)) AS distance_miles,
        TRY_CAST(NULLIF(TRIM("TransitHours"), '') AS DECIMAL(8,2)) AS transit_hours,
        TRY_CAST(NULLIF(TRIM("FreightCostUSD"), '') AS DECIMAL(12,2)) AS freight_cost,
        TRY_CAST(NULLIF(TRIM("FreightCostPerPackUSD"), '') AS DECIMAL(12,4)) AS freight_cost_per_pack,
        CASE UPPER(NULLIF(TRIM("ColdChainRequiredFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS cold_chain_required,
        CASE UPPER(NULLIF(TRIM("OnTimeDeliveryFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS on_time,
        CASE UPPER(NULLIF(TRIM("InFullDeliveryFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS in_full,
        CASE UPPER(NULLIF(TRIM("OTIFFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS otif,
        CASE UPPER(NULLIF(TRIM("TemperatureExcursionFlag"), '')) WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE END AS temperature_excursion
    FROM bronze_source.bronze.shipment_line
    WHERE "_source_batch_id" = getvariable('source_batch_id')
       -- retry rows that were only waiting for their medicine / production batch to be loaded
       OR "_source_ods_row_id" IN (
           SELECT held.source_ods_row_id
           FROM silver_db.silver.quarantine_rows AS held
           WHERE held.source_table = 'ods.shipment_line'
             AND regexp_full_match(held.reason_codes, '(MEDICINE|BATCH)_NOT_FOUND(\|(MEDICINE|BATCH)_NOT_FOUND)*')
             AND held.source_batch_id <> getvariable('source_batch_id')
       )
),
assessed AS (
    SELECT *,
        CONCAT_WS('|',
            CASE WHEN shipment_id IS NULL THEN 'SHIPMENT_ID_REQUIRED' END,
            CASE WHEN line_number IS NULL OR line_number < 1 THEN 'SHIPMENT_LINE_NUMBER_INVALID' END,
            CASE WHEN plant_id IS NULL THEN 'ORIGIN_PLANT_ID_REQUIRED' END,
            CASE WHEN warehouse_id IS NULL THEN 'DESTINATION_WAREHOUSE_ID_REQUIRED' END,
            CASE WHEN batch_id IS NULL THEN 'PRODUCTION_BATCH_ID_REQUIRED' END,
            CASE WHEN medicine_id IS NULL THEN 'MEDICINE_ID_REQUIRED' END,
            CASE WHEN medicine_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.medicine AS medicine
                WHERE medicine."MedicineID" = parsed.medicine_id
            ) THEN 'MEDICINE_NOT_FOUND' END,
            CASE WHEN batch_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.manufacturing_batch AS batch
                WHERE batch."ProductionBatchID" = parsed.batch_id
            ) THEN 'BATCH_NOT_FOUND' END,
            CASE WHEN dispatch_date IS NULL THEN 'DISPATCH_DATE_INVALID' END,
            CASE WHEN delivery_date IS NULL THEN 'DELIVERY_DATE_INVALID' END,
            CASE WHEN NULLIF(TRIM("PromisedDeliveryDate"), '') IS NOT NULL AND promised_date IS NULL
                 THEN 'PROMISED_DATE_INVALID' END,
            CASE WHEN delivery_date < dispatch_date THEN 'DELIVERY_BEFORE_DISPATCH' END,
            CASE WHEN shipped_qty IS NULL OR received_qty IS NULL OR damaged_qty IS NULL OR short_qty IS NULL
                 THEN 'QUANTITY_INVALID' END,
            CASE WHEN shipped_qty < 0 OR received_qty < 0 OR damaged_qty < 0 OR short_qty < 0
                 THEN 'NEGATIVE_SHIPMENT_QUANTITY' END,
            CASE WHEN received_qty + damaged_qty + short_qty <> shipped_qty THEN 'SHIPMENT_QUANTITY_MISMATCH' END,
            CASE WHEN freight_cost < 0 OR freight_cost_per_pack < 0 THEN 'NEGATIVE_FREIGHT_COST' END,
            CASE WHEN transport_mode IS NULL OR cold_chain_required IS NULL OR on_time IS NULL OR in_full IS NULL
                   OR otif IS NULL OR temperature_excursion IS NULL THEN 'INVALID_FLAG' END
        ) AS reason_codes
    FROM parsed
)
SELECT * FROM assessed;

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.shipment_line', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number", reason_codes, current_timestamp
FROM shipment_assessed
WHERE reason_codes <> '';

CREATE OR REPLACE TEMP TABLE shipment_ranked AS
SELECT
    *,
    ROW_NUMBER() OVER (
        PARTITION BY shipment_id, line_number ORDER BY "_source_ingested_at" DESC, "_source_ods_row_id" DESC
    ) AS line_rank
FROM shipment_assessed
WHERE reason_codes = '';

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT 'ods.shipment_line', "_source_ods_row_id", "_source_batch_id", "_source_file",
       "_source_row_number", 'DUPLICATE_SHIPMENT_LINE_SUPERSEDED', current_timestamp
FROM shipment_ranked
WHERE line_rank > 1;

CREATE OR REPLACE TEMP TABLE shipment_valid AS
SELECT *,
    MD5(CONCAT_WS(CHR(31), transport_mode, cold_chain_required::VARCHAR, on_time::VARCHAR,
                  in_full::VARCHAR, otif::VARCHAR, temperature_excursion::VARCHAR)) AS shipment_profile_hash
FROM shipment_ranked
WHERE line_rank = 1;

DELETE FROM silver_db.silver.quarantine_rows
WHERE source_table = 'ods.shipment_line'
  AND source_ods_row_id IN (SELECT "_source_ods_row_id" FROM shipment_valid);

-- SCD1 plant and warehouse attributes: the latest shipment wins
INSERT INTO silver_db.silver.plant
SELECT plant_id, plant_gln, plant_name
FROM shipment_valid
QUALIFY ROW_NUMBER() OVER (PARTITION BY plant_id ORDER BY "_source_ingested_at" DESC, "_source_ods_row_id" DESC) = 1
ON CONFLICT ("PlantID") DO UPDATE SET
    "PlantGLN" = EXCLUDED."PlantGLN",
    "PlantName" = EXCLUDED."PlantName";

INSERT INTO silver_db.silver.warehouse ("WarehouseID", "WarehouseGLN", "WarehouseName", "City", "State", "CountryCode")
SELECT warehouse_id, warehouse_gln, warehouse_name, warehouse_city, warehouse_state, COALESCE(country_code, 'US')
FROM shipment_valid
QUALIFY ROW_NUMBER() OVER (PARTITION BY warehouse_id ORDER BY "_source_ingested_at" DESC, "_source_ods_row_id" DESC) = 1
ON CONFLICT ("WarehouseID") DO UPDATE SET
    "WarehouseGLN" = EXCLUDED."WarehouseGLN",
    "WarehouseName" = EXCLUDED."WarehouseName",
    "City" = EXCLUDED."City",
    "State" = EXCLUDED."State",
    "CountryCode" = EXCLUDED."CountryCode";

-- same State -> Region mapping as Phase 1 (03_transform_hospital_demand.sql)
INSERT INTO silver_db.silver.location
SELECT DISTINCT
    warehouse_city,
    warehouse_state,
    COALESCE(country_code, 'US'),
    CASE
        WHEN warehouse_state IN ('CT','ME','MA','NH','RI','VT','NJ','NY','PA') THEN 'Northeast'
        WHEN warehouse_state IN ('IL','IN','MI','OH','WI','IA','KS','MN','MO','NE','ND','SD') THEN 'Midwest'
        WHEN warehouse_state IN ('DE','FL','GA','MD','NC','SC','VA','DC','WV','AL','KY','MS','TN','AR','LA','OK','TX') THEN 'South'
        WHEN warehouse_state IN ('AZ','CO','ID','MT','NV','NM','UT','WY','AK','CA','HI','OR','WA') THEN 'West'
        ELSE 'Unknown'
    END
FROM shipment_valid
WHERE warehouse_city IS NOT NULL AND warehouse_state IS NOT NULL
ON CONFLICT ("City", "State", "CountryCode") DO NOTHING;

INSERT INTO silver_db.silver.shipment_profile
SELECT DISTINCT shipment_profile_hash, transport_mode, cold_chain_required, on_time, in_full, otif, temperature_excursion
FROM shipment_valid
ON CONFLICT ("ShipmentProfileHash") DO NOTHING;

INSERT OR REPLACE INTO silver_db.silver.shipment_line
SELECT
    shipment_id, line_number, sscc18, order_id, batch_id, medicine_id, plant_id, warehouse_id,
    carrier_id, carrier_name, shipment_profile_hash, dispatch_date, promised_date, delivery_date,
    shipment_status, exception_reason, shipped_qty, received_qty, damaged_qty, short_qty,
    distance_miles, transit_hours, freight_cost, freight_cost_per_pack,
    "_source_ods_row_id", "_source_batch_id", "_source_file", "_source_row_number", "_source_ingested_at"
FROM shipment_valid;

INSERT INTO silver_db.silver.processed_bronze_batches
SELECT
    'ods.shipment_line',
    getvariable('source_batch_id'),
    getvariable('silver_batch_id'),
    (SELECT COUNT(*) FROM bronze_source.bronze.shipment_line
     WHERE "_source_batch_id" = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM shipment_valid),
    (SELECT COUNT(*) FROM silver_db.silver.quarantine_rows
     WHERE source_table = 'ods.shipment_line'
       AND source_batch_id = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM silver_db.silver.dq_warnings
     WHERE source_table = 'ods.shipment_line'
       AND source_batch_id = getvariable('source_batch_id')),
    current_timestamp
ON CONFLICT (source_table, source_batch_id) DO NOTHING;
