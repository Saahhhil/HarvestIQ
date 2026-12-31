ALTER TABLE raw_purchases_anonymized
ADD COLUMN IF NOT EXISTS row_status VARCHAR DEFAULT '';

ALTER TABLE raw_purchases_anonymized
ADD COLUMN IF NOT EXISTS status_reason VARCHAR DEFAULT '';

WITH dupes AS (
    SELECT
        source_file,
        row_num,
        ROW_NUMBER() OVER (
            PARTITION BY TXN_NO, TXN_DATE, TYPE, VARIETY, QTY, UNIT, RATE, MARKET
            ORDER BY source_file, row_num
        ) AS rn
    FROM raw_purchases_anonymized
)
UPDATE raw_purchases_anonymized AS r
SET
    row_status = CASE
        WHEN d.rn > 1 THEN 'set aside'
        WHEN LOWER(TRIM(COALESCE(r.TXN_NO, ''))) LIKE '%test%' THEN 'set aside'
        WHEN LOWER(TRIM(COALESCE(r.TYPE, ''))) IN ('oil sale', 'meal sale') THEN 'set aside'
        WHEN r.TXN_DATE IS NULL OR TRIM(r.TXN_DATE) = '' THEN 'set aside'
        WHEN r.QTY IS NULL OR TRY_CAST(r.QTY AS DOUBLE) <= 0 THEN 'set aside'
        WHEN r.RATE IS NULL OR TRY_CAST(r.RATE AS DOUBLE) <= 0 THEN 'set aside'
        WHEN r.MARKET IS NULL OR TRIM(r.MARKET) = '' THEN 'set aside'
        WHEN TRY_CAST(r.RATE AS DOUBLE) < 100 THEN 'loaded with correction'
        WHEN LOWER(TRIM(r.UNIT)) IN ('bag', 'bags', 'kg', 'kgs') THEN 'loaded with correction'
        WHEN LOWER(TRIM(COALESCE(r.MOISTURE, ''))) = 'wet' THEN 'loaded with correction'
        WHEN r.MOISTURE LIKE '%\%%' ESCAPE '\' OR r.FOREIGN_MATTER LIKE '%\%%' ESCAPE '\' THEN 'loaded with correction'
        WHEN LOWER(TRIM(r.MARKET)) IN ('own plant', 'indore') THEN 'loaded with correction'
        ELSE 'loaded'
    END,
    status_reason = CASE
        WHEN d.rn > 1 THEN 'Exact duplicate row'
        WHEN LOWER(TRIM(COALESCE(r.TXN_NO, ''))) LIKE '%test%' THEN 'Test entry'
        WHEN LOWER(TRIM(COALESCE(r.TYPE, ''))) IN ('oil sale', 'meal sale') THEN 'Non-purchase context row (Oil/Meal Sale - Rule 6)'
        WHEN r.TXN_DATE IS NULL OR TRIM(r.TXN_DATE) = '' THEN 'Missing transaction date'
        WHEN r.QTY IS NULL OR TRY_CAST(r.QTY AS DOUBLE) <= 0 THEN 'Missing or non-positive quantity'
        WHEN r.RATE IS NULL OR TRY_CAST(r.RATE AS DOUBLE) <= 0 THEN 'Missing or non-positive rate'
        WHEN r.MARKET IS NULL OR TRIM(r.MARKET) = '' THEN 'Missing buy point / market'
        WHEN TRY_CAST(r.RATE AS DOUBLE) < 100 THEN 'Rate < 100 converted from per-kg to per-quintal (Rule 2)'
        WHEN LOWER(TRIM(r.UNIT)) IN ('bag', 'bags', 'kg', 'kgs') THEN 'Quantity converted to quintals (Rule 1: 1 bag = 60 kg)'
        WHEN LOWER(TRIM(COALESCE(r.MOISTURE, ''))) = 'wet' THEN 'Moisture "wet" imputed to 14.0% and flagged (Client Rule)'
        WHEN r.MOISTURE LIKE '%\%%' ESCAPE '\' OR r.FOREIGN_MATTER LIKE '%\%%' ESCAPE '\' THEN 'Stripped % symbol from quality column'
        WHEN LOWER(TRIM(r.MARKET)) IN ('own plant', 'indore') THEN 'Standardized market name to Plant Gate / Indore Mandi'
        ELSE 'Clean as received'
    END
FROM dupes AS d
WHERE r.source_file = d.source_file
  AND r.row_num = d.row_num;

CREATE OR REPLACE TABLE set_aside_rows AS
SELECT
    source_file,
    row_num,
    TXN_NO,
    TXN_DATE,
    TYPE,
    MARKET,
    status_reason AS reason
FROM raw_purchases_anonymized
WHERE row_status = 'set aside';