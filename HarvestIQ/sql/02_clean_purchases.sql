CREATE OR REPLACE TABLE clean_purchases AS SELECT
TXN_NO ,TXN_DATE,TYPE, farmer_code,VARIETY,
    CASE
        WHEN LOWER(TRIM(UNIT)) IN ('qtl', 'quintal', 'quintals') THEN TRY_CAST(QTY AS DOUBLE)
        WHEN LOWER(TRIM(UNIT)) IN ('kg', 'kgs', 'kilogram')      THEN TRY_CAST(QTY AS DOUBLE) / 100.0
        WHEN LOWER(TRIM(UNIT)) IN ('bag', 'bags')                THEN (TRY_CAST(QTY AS DOUBLE) * 60.0) / 100.0
        ELSE NULL
    END AS qty_qtl,
    'Qtl' AS unit,
    CASE
        WHEN TRY_CAST(RATE AS DOUBLE) < 100 THEN TRY_CAST(RATE AS DOUBLE) * 100.0
        ELSE TRY_CAST(RATE AS DOUBLE)
    END AS rate_per_qtl,
    CASE
        WHEN LOWER(TRIM(MARKET)) IN ('own plant', 'plant gate') THEN 'Plant Gate'
        WHEN LOWER(TRIM(MARKET)) IN ('indore', 'indore mandi')  THEN 'Indore Mandi'
        WHEN LOWER(TRIM(MARKET)) = 'dewas mandi'                THEN 'Dewas Mandi'
        ELSE TRIM(MARKET)
    END AS market_clean,
    CASE
        WHEN LOWER(TRIM(COALESCE(MOISTURE, ''))) = 'wet' THEN 14.0
        ELSE TRY_CAST(REPLACE(TRIM(MOISTURE), '%', '') AS DOUBLE)
    END AS moisture_pct,
    (LOWER(TRIM(COALESCE(MOISTURE, ''))) = 'wet') AS is_moisture_imputed,
    TRY_CAST(REPLACE(TRIM(FOREIGN_MATTER), '%', '') AS DOUBLE) AS fm_pct,
    row_status,
    status_reason
FROM raw_purchases_anonymized
WHERE row_status IN ('loaded', 'loaded with correction');