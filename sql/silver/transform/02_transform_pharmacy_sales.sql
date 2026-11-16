CREATE OR REPLACE TEMP TABLE sales_assessed AS
WITH parsed AS (
    SELECT
        *,
        NULLIF(TRIM("SalesTransactionID"), '') AS transaction_id,
        TRY_CAST(NULLIF(TRIM("SalesDate"), '') AS DATE) AS sales_date,
        TRY_CAST(NULLIF(TRIM("SalesTimestampUTC"), '') AS TIMESTAMPTZ) AS sales_timestamp_utc,
        NULLIF(TRIM("SalesChannel"), '') AS sales_channel,
        NULLIF(TRIM("PharmacyID"), '') AS pharmacy_id,
        NULLIF(TRIM("PharmacyGLN"), '') AS pharmacy_gln,
        NULLIF(TRIM("PharmacyName"), '') AS pharmacy_name,
        NULLIF(TRIM("PharmacyType"), '') AS pharmacy_type,
        NULLIF(TRIM("HospitalID"), '') AS hospital_id,
        NULLIF(TRIM("PharmacyCity"), '') AS pharmacy_city,
        UPPER(NULLIF(TRIM("PharmacyState"), '')) AS pharmacy_state,
        UPPER(NULLIF(TRIM("CountryCode"), '')) AS country_code,
        NULLIF(TRIM("PharmacyOrderID"), '') AS pharmacy_order_id,
        NULLIF(TRIM("PharmacyDeliveryID"), '') AS pharmacy_delivery_id,
        TRY_CAST(NULLIF(TRIM("PharmacyDeliveryDate"), '') AS DATE) AS pharmacy_delivery_date,
        NULLIF(TRIM("WarehouseLotID"), '') AS warehouse_lot_id,
        NULLIF(TRIM("ProductionBatchID"), '') AS production_batch_id,
        NULLIF(TRIM("MedicineID"), '') AS medicine_id,
        TRY_CAST(NULLIF(TRIM("BatchExpiryDate"), '') AS DATE) AS batch_expiry_date,
        TRY_CAST(NULLIF(TRIM("DaysToExpiryAtSale"), '') AS INTEGER) AS days_to_expiry,
        TRY_CAST(NULLIF(TRIM("QuantitySoldPacks"), '') AS INTEGER) AS quantity_sold,
        TRY_CAST(NULLIF(TRIM("GrossSalesAmountUSD"), '') AS DECIMAL(12,2)) AS gross_sales,
        TRY_CAST(NULLIF(TRIM("DiscountAmountUSD"), '') AS DECIMAL(12,2)) AS discount_amount,
        TRY_CAST(NULLIF(TRIM("NetSalesAmountUSD"), '') AS DECIMAL(12,2)) AS net_sales,
        TRY_CAST(NULLIF(TRIM("SalesTaxUSD"), '') AS DECIMAL(12,2)) AS sales_tax,
        TRY_CAST(NULLIF(TRIM("CostOfGoodsSoldUSD"), '') AS DECIMAL(12,2)) AS cost_of_goods_sold,
        TRY_CAST(NULLIF(TRIM("GrossMarginUSD"), '') AS DECIMAL(12,2)) AS gross_margin,
        TRY_CAST(NULLIF(TRIM("ReturnedQuantityPacks"), '') AS INTEGER) AS returned_quantity,
        TRY_CAST(NULLIF(TRIM("UnitRetailPriceUSD"), '') AS DECIMAL(10,2)) AS unit_retail_price,
        CASE UPPER(NULLIF(TRIM("PrescriptionRequiredFlag"), ''))
            WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE
        END AS prescription_required_flag,
        CASE UPPER(NULLIF(TRIM("ReturnFlag"), ''))
            WHEN 'Y' THEN TRUE WHEN 'N' THEN FALSE
        END AS return_flag,
        NULLIF(TRIM("CustomerSegment"), '') AS customer_segment,
        NULLIF(TRIM("PayerType"), '') AS payer_type,
        NULLIF(TRIM("PaymentMethod"), '') AS payment_method,
        NULLIF(TRIM("PromotionCode"), '') AS promotion_code,
        NULLIF(TRIM("SaleStatus"), '') AS sale_status,
        NULLIF(TRIM("EcommerceDeliveryStatus"), '') AS ecommerce_delivery_status
    FROM bronze_source.bronze.pharmacy_sales
    WHERE "_source_batch_id" = getvariable('source_batch_id')
       -- retry rows from earlier batches that were only rejected because their medicine was not loaded yet
       OR "_source_ods_row_id" IN (
           SELECT held.source_ods_row_id
           FROM silver_db.silver.quarantine_rows AS held
           WHERE held.source_table = 'ods.pharmacy_sales'
             AND held.reason_codes = 'MEDICINE_NOT_FOUND'
             AND held.source_batch_id <> getvariable('source_batch_id')
       )
),
assessed AS (
    SELECT *,
        CASE
            WHEN LOWER(COALESCE(sales_channel, '')) = 'ecommerce'
                THEN 'E-commerce'
            WHEN LOWER(COALESCE(pharmacy_type, '')) = 'hospital pharmacy'
                THEN 'Hospital'
            ELSE 'Retail'
        END AS channel_group,
        COALESCE(returned_quantity, 0) AS returned_quantity_clean,
        CONCAT_WS('|',
            CASE WHEN transaction_id IS NULL THEN 'SALES_TRANSACTION_ID_REQUIRED' END,
            CASE WHEN sales_date IS NULL OR sales_date < DATE '2023-01-01' OR sales_date > CURRENT_DATE THEN 'SALES_DATE_INVALID' END,
            CASE WHEN NULLIF(TRIM("SalesTimestampUTC"), '') IS NOT NULL AND sales_timestamp_utc IS NULL THEN 'SALES_TIMESTAMP_INVALID' END,
            CASE WHEN pharmacy_id IS NULL THEN 'PHARMACY_ID_REQUIRED' END,
            CASE WHEN pharmacy_id IS NOT NULL AND pharmacy_city IS NULL THEN 'PHARMACY_CITY_REQUIRED' END,
            CASE WHEN pharmacy_id IS NOT NULL AND pharmacy_state IS NULL THEN 'PHARMACY_STATE_REQUIRED' END,
            CASE WHEN medicine_id IS NULL THEN 'MEDICINE_ID_REQUIRED' END,
            CASE WHEN medicine_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM silver_db.silver.medicine AS medicine
                WHERE medicine."MedicineID" = parsed.medicine_id
            ) THEN 'MEDICINE_NOT_FOUND' END,
            CASE WHEN NULLIF(TRIM("PharmacyDeliveryDate"), '') IS NOT NULL AND pharmacy_delivery_date IS NULL THEN 'DELIVERY_DATE_INVALID' END,
            CASE WHEN NULLIF(TRIM("BatchExpiryDate"), '') IS NOT NULL AND batch_expiry_date IS NULL THEN 'BATCH_EXPIRY_DATE_INVALID' END,
            CASE WHEN NULLIF(TRIM("DaysToExpiryAtSale"), '') IS NOT NULL AND days_to_expiry IS NULL THEN 'DAYS_TO_EXPIRY_INVALID' END,
            CASE WHEN NULLIF(TRIM("QuantitySoldPacks"), '') IS NULL OR quantity_sold IS NULL THEN 'QUANTITY_INVALID' END,
            CASE WHEN quantity_sold IS NOT NULL AND quantity_sold <= 0 THEN 'QUANTITY_NOT_POSITIVE' END,
            CASE WHEN NULLIF(TRIM("UnitRetailPriceUSD"), '') IS NULL OR unit_retail_price IS NULL THEN 'UNIT_RETAIL_PRICE_INVALID' END,
            CASE WHEN unit_retail_price IS NOT NULL AND unit_retail_price <= 0 THEN 'UNIT_RETAIL_PRICE_NOT_POSITIVE' END,
            CASE WHEN NULLIF(TRIM("GrossSalesAmountUSD"), '') IS NOT NULL AND gross_sales IS NULL THEN 'GROSS_SALES_INVALID' END,
            CASE WHEN NULLIF(TRIM("DiscountAmountUSD"), '') IS NOT NULL AND discount_amount IS NULL THEN 'DISCOUNT_AMOUNT_INVALID' END,
            CASE WHEN NULLIF(TRIM("NetSalesAmountUSD"), '') IS NOT NULL AND net_sales IS NULL THEN 'NET_SALES_INVALID' END,
            CASE WHEN NULLIF(TRIM("SalesTaxUSD"), '') IS NOT NULL AND sales_tax IS NULL THEN 'SALES_TAX_INVALID' END,
            CASE WHEN NULLIF(TRIM("CostOfGoodsSoldUSD"), '') IS NOT NULL AND cost_of_goods_sold IS NULL THEN 'COST_OF_GOODS_SOLD_INVALID' END,
            CASE WHEN NULLIF(TRIM("GrossMarginUSD"), '') IS NOT NULL AND gross_margin IS NULL THEN 'GROSS_MARGIN_INVALID' END,
            CASE WHEN NULLIF(TRIM("ReturnedQuantityPacks"), '') IS NOT NULL AND returned_quantity IS NULL THEN 'RETURNED_QUANTITY_INVALID' END,
            CASE WHEN returned_quantity IS NOT NULL AND returned_quantity < 0 THEN 'RETURNED_QUANTITY_NEGATIVE' END,
            CASE WHEN NULLIF(TRIM("PrescriptionRequiredFlag"), '') IS NOT NULL AND prescription_required_flag IS NULL THEN 'PRESCRIPTION_FLAG_INVALID' END,
            CASE WHEN NULLIF(TRIM("ReturnFlag"), '') IS NOT NULL AND return_flag IS NULL THEN 'RETURN_FLAG_INVALID' END
        ) AS reason_codes
    FROM parsed
)
SELECT * FROM assessed;

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT
    'ods.pharmacy_sales',
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    reason_codes,
    current_timestamp
FROM sales_assessed
WHERE reason_codes <> '';

CREATE OR REPLACE TEMP TABLE sales_ranked AS
SELECT
    *,
    ROW_NUMBER() OVER (
        PARTITION BY transaction_id
        ORDER BY "_source_ingested_at", "_source_ods_row_id"
    ) AS transaction_rank
FROM sales_assessed
WHERE reason_codes = '';

INSERT OR REPLACE INTO silver_db.silver.quarantine_rows
SELECT
    'ods.pharmacy_sales',
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    CASE
        WHEN transaction_rank > 1 THEN 'DUPLICATE_SALES_TRANSACTION_IN_BATCH'
        ELSE 'DUPLICATE_SALES_TRANSACTION_ALREADY_LOADED'
    END,
    current_timestamp
FROM sales_ranked
WHERE transaction_rank > 1
   OR EXISTS (
       SELECT 1
       FROM silver_db.silver.sales_transaction AS existing
       WHERE existing."SalesTransactionID" = sales_ranked.transaction_id
   );

CREATE OR REPLACE TEMP TABLE sales_valid AS
SELECT *
FROM sales_ranked
WHERE transaction_rank = 1
  AND NOT EXISTS (
      SELECT 1
      FROM silver_db.silver.sales_transaction AS existing
      WHERE existing."SalesTransactionID" = sales_ranked.transaction_id
  );

-- rows that now pass are no longer quarantined
DELETE FROM silver_db.silver.quarantine_rows
WHERE source_table = 'ods.pharmacy_sales'
  AND source_ods_row_id IN (SELECT "_source_ods_row_id" FROM sales_valid);

INSERT INTO silver_db.silver.location
SELECT DISTINCT
    pharmacy_city,
    pharmacy_state,
    COALESCE(country_code, 'US'),
    CASE
        WHEN pharmacy_state IN ('CT','ME','MA','NH','RI','VT','NJ','NY','PA') THEN 'Northeast'
        WHEN pharmacy_state IN ('IL','IN','MI','OH','WI','IA','KS','MN','MO','NE','ND','SD') THEN 'Midwest'
        WHEN pharmacy_state IN ('DE','FL','GA','MD','NC','SC','VA','DC','WV','AL','KY','MS','TN','AR','LA','OK','TX') THEN 'South'
        WHEN pharmacy_state IN ('AZ','CO','ID','MT','NV','NM','UT','WY','AK','CA','HI','OR','WA') THEN 'West'
        ELSE 'Unknown'
    END
FROM sales_valid
WHERE pharmacy_city IS NOT NULL AND pharmacy_state IS NOT NULL
ON CONFLICT ("City", "State", "CountryCode") DO NOTHING;

INSERT INTO silver_db.silver.pharmacy (
    "PharmacyID", "PharmacyGLN", "PharmacyName", "PharmacyType",
    "City", "State", "CountryCode", "_source_ods_row_id",
    "_source_batch_id", "_source_file", "_source_row_number",
    "_source_ingested_at"
)
SELECT
    pharmacy_id,
    pharmacy_gln,
    pharmacy_name,
    pharmacy_type,
    pharmacy_city,
    pharmacy_state,
    COALESCE(country_code, 'US'),
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    "_source_ingested_at"
FROM sales_valid
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY pharmacy_id
    ORDER BY "_source_ingested_at" DESC, "_source_ods_row_id" DESC
) = 1
ON CONFLICT ("PharmacyID") DO UPDATE SET
    "PharmacyGLN" = EXCLUDED."PharmacyGLN",
    "PharmacyName" = EXCLUDED."PharmacyName",
    "PharmacyType" = EXCLUDED."PharmacyType",
    "City" = EXCLUDED."City",
    "State" = EXCLUDED."State",
    "CountryCode" = EXCLUDED."CountryCode",
    "_source_ods_row_id" = EXCLUDED."_source_ods_row_id",
    "_source_batch_id" = EXCLUDED."_source_batch_id",
    "_source_file" = EXCLUDED."_source_file",
    "_source_row_number" = EXCLUDED."_source_row_number",
    "_source_ingested_at" = EXCLUDED."_source_ingested_at";

INSERT INTO silver_db.silver.sales_profile
SELECT DISTINCT
    MD5(CONCAT_WS(CHR(31),
        channel_group,
        COALESCE(sales_channel, 'Unknown'),
        COALESCE(pharmacy_type, 'Unknown'),
        COALESCE(customer_segment, 'Unknown'),
        COALESCE(payer_type, 'Unknown'),
        COALESCE(payment_method, 'Unknown'),
        COALESCE(promotion_code, 'NONE'),
        COALESCE(CAST(prescription_required_flag AS VARCHAR), 'Unknown'),
        COALESCE(CAST(return_flag AS VARCHAR), 'Unknown'),
        COALESCE(sale_status, 'Unknown'),
        COALESCE(ecommerce_delivery_status, 'Unknown')
    )),
    channel_group,
    COALESCE(sales_channel, 'Unknown'),
    COALESCE(pharmacy_type, 'Unknown'),
    COALESCE(customer_segment, 'Unknown'),
    COALESCE(payer_type, 'Unknown'),
    COALESCE(payment_method, 'Unknown'),
    COALESCE(promotion_code, 'NONE'),
    COALESCE(prescription_required_flag, FALSE),
    COALESCE(return_flag, FALSE),
    COALESCE(sale_status, 'Unknown'),
    COALESCE(ecommerce_delivery_status, 'Unknown')
FROM sales_valid
ON CONFLICT ("SalesProfileHash") DO NOTHING;

INSERT INTO silver_db.silver.sales_transaction (
    "SalesTransactionID", "SalesDate", "SalesTimestampUTC",
    "SalesProfileHash", "PharmacyID", "HospitalID", "MedicineID",
    "PharmacyOrderID", "PharmacyDeliveryID", "PharmacyDeliveryDate",
    "WarehouseLotID", "ProductionBatchID", "BatchExpiryDate",
    "DaysToExpiryAtSale", "QuantitySoldPacks", "GrossSalesAmountUSD",
    "DiscountAmountUSD", "NetSalesAmountUSD", "SalesTaxUSD",
    "CostOfGoodsSoldUSD", "GrossMarginUSD", "ReturnedQuantityPacks",
    "UnitRetailPriceUSD", "_source_ods_row_id", "_source_batch_id",
    "_source_file", "_source_row_number", "_source_ingested_at"
)
SELECT
    transaction_id,
    sales_date,
    sales_timestamp_utc,
    MD5(CONCAT_WS(CHR(31),
        channel_group,
        COALESCE(sales_channel, 'Unknown'),
        COALESCE(pharmacy_type, 'Unknown'),
        COALESCE(customer_segment, 'Unknown'),
        COALESCE(payer_type, 'Unknown'),
        COALESCE(payment_method, 'Unknown'),
        COALESCE(promotion_code, 'NONE'),
        COALESCE(CAST(prescription_required_flag AS VARCHAR), 'Unknown'),
        COALESCE(CAST(return_flag AS VARCHAR), 'Unknown'),
        COALESCE(sale_status, 'Unknown'),
        COALESCE(ecommerce_delivery_status, 'Unknown')
    )),
    pharmacy_id,
    hospital_id,
    medicine_id,
    pharmacy_order_id,
    pharmacy_delivery_id,
    pharmacy_delivery_date,
    warehouse_lot_id,
    production_batch_id,
    batch_expiry_date,
    days_to_expiry,
    quantity_sold,
    gross_sales,
    discount_amount,
    net_sales,
    sales_tax,
    cost_of_goods_sold,
    gross_margin,
    CASE WHEN return_flag = FALSE THEN 0 ELSE returned_quantity_clean END,
    unit_retail_price,
    "_source_ods_row_id",
    "_source_batch_id",
    "_source_file",
    "_source_row_number",
    "_source_ingested_at"
FROM sales_valid;

INSERT INTO silver_db.silver.dq_warnings
SELECT
    'ods.pharmacy_sales',
    "_source_ods_row_id",
    "_source_batch_id",
    'SALES_AMOUNT_RECONCILIATION',
    'Gross - discount = net or net - cost = margin differs by more than 0.01',
    current_timestamp
FROM sales_valid
WHERE (gross_sales IS NOT NULL AND discount_amount IS NOT NULL AND net_sales IS NOT NULL
       AND ABS(gross_sales - discount_amount - net_sales) > 0.01)
   OR (net_sales IS NOT NULL AND cost_of_goods_sold IS NOT NULL AND gross_margin IS NOT NULL
       AND ABS(net_sales - cost_of_goods_sold - gross_margin) > 0.01)
ON CONFLICT (source_table, source_ods_row_id, warning_code) DO NOTHING;

INSERT INTO silver_db.silver.dq_warnings
SELECT
    'ods.pharmacy_sales',
    "_source_ods_row_id",
    "_source_batch_id",
    'RETURN_QUANTITY_CONSISTENCY',
    'Return flag and returned quantity are inconsistent',
    current_timestamp
FROM sales_valid
WHERE (return_flag = FALSE AND returned_quantity_clean > 0)
   OR (return_flag = TRUE AND returned_quantity_clean > quantity_sold)
ON CONFLICT (source_table, source_ods_row_id, warning_code) DO NOTHING;

INSERT INTO silver_db.silver.processed_bronze_batches
SELECT
    'ods.pharmacy_sales',
    getvariable('source_batch_id'),
    getvariable('silver_batch_id'),
    (SELECT COUNT(*) FROM bronze_source.bronze.pharmacy_sales
     WHERE "_source_batch_id" = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM silver_db.silver.sales_transaction
     WHERE "_source_batch_id" = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM silver_db.silver.quarantine_rows
     WHERE source_table = 'ods.pharmacy_sales'
       AND source_batch_id = getvariable('source_batch_id')),
    (SELECT COUNT(*) FROM silver_db.silver.dq_warnings
     WHERE source_table = 'ods.pharmacy_sales'
       AND source_batch_id = getvariable('source_batch_id')),
    current_timestamp
ON CONFLICT (source_table, source_batch_id) DO NOTHING;
