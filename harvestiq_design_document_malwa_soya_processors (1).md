# HarvestIQ Release 1.0 — Design Document

**Client:** Malwa Soya Processors Pvt. Ltd., Indore
**Document Reference:** Based on BRD `LV/DEL/BRD/2026-252` (v1.0) & Public Market Data Guide `LV/DEL/NOTE/2026-151`
**Version:** 1.1 (Updated per Client Review Feedback)
**Status:** Resubmitted for Client Approval (Build paused past first data slice until written OK)
**Date Sent:** 27 December 2026

## 1. Data flow

* **Input files:** Twelve monthly ledger exports (`MSP_soybean_purchases_Dec25_Nov26.zip`, 4,267 total rows covering Dec 2025–Nov 2026) and unedited public daily wholesale price & arrival files for Soybean at Indore and Dewas APMCs from Agmarknet (via CEDA Ashoka University and `agmarknet.gov.in`).
* **Cleaning steps:** Automated Python 3.11+ (Polars/pandas) ingestion with Pandera schema/value validation, PII stripping into anonymous farmer/agent codes, date/unit/rate standardization (Rules 1 & 2), deterministic quality parsing (`"wet"` $\rightarrow$ 14% moisture + flag; `"dagi"` $\rightarrow$ `Below FAQ`), and routing of duplicates, test rows, and unparseable records into a documented quarantine table.
* **Output tables:** Clean, reconciled DuckDB views and Parquet tables (`fact_purchases`, `fact_sales_context`, `fact_public_prices`, `dim_party`, `dim_market`, `dim_calendar`, `audit_row_reconciliation`, and `quarantine_rows`) serving a mobile-ready Streamlit dashboard.

## 2. Architecture & Tech Stack

| Layer | Technology | Role |
| ----- | ----- | ----- |
| **Ingestion & Cleaning** | Python 3.11+, Polars (or pandas) | Read raw files without manual edits; apply deterministic cleaning rules. |
| **Validation** | Pandera | Run column-level checks on every execution; fail fast with clear error messages. |
| **Storage & Modeling** | Parquet + DuckDB (documented SQL) | Store clean tables; define each business measure exactly once in SQL. |
| **Dashboard** | Streamlit | Mobile-responsive UI for MD & Procurement; loads in $< 5$ seconds. |
| **Reproducibility & CI** | Docker, GitHub Actions | One-command rebuild on a clean machine; automated tests on every PR. |

*Note: Forecasting (Release 2.0), oil/meal yield, and commodity exchange hedging are explicitly out of scope for Release 1.0.*

## 3. Tables and How They Are Built

All tables are generated from documented SQL scripts in `sql/` over Parquet files stored in `data/processed/`. Raw files remain untouched in `data/raw/` (excluded from Git via `.gitignore`).

### 3.1 Dimension Tables

* **`dim_party`**: Maps raw `PARTY_NAME` and `MOBILE` to deterministic, salted anonymous codes (e.g., `FRM-0001`, `AGT-0001`) and party role (`Farmer`, `Agent`, `Buyer`). **No personal data (names or phone numbers) exists in this table or any downstream output.**
* **`dim_market`**: Standardized buy points (`Plant Gate`, `Indore Mandi`, `Dewas Mandi`, `Other/Unknown`) mapped from raw ledger strings (`Own plant`, `Plant gate`, `Indore`, `Indore mandi`, `Dewas mandi`) and Agmarknet market IDs.
* **`dim_calendar`**: Continuous daily calendar from `2025-12-01` to `2026-11-30` with ISO week, month, season flag (peak Oct–Jan), and applicable Kharif MSP rate.

### 3.2 Fact & Audit Tables

* **`fact_purchases`**: All valid soybean purchase transactions (`PUR`, `Purchase`, `Kharidi`) standardized to Quintals, Rupees per Quintal, numeric Moisture %, numeric Foreign Matter %, `variety_group` (`Yellow` vs. `Black`), `faq_grade` (`FAQ` vs. `Below FAQ`), `is_moisture_imputed` flag, Standard Quality Weight/Rate, and itemized Landed Cost components.
* **`fact_sales_context`**: `Meal Sale` and `Oil Sale` rows kept strictly for context (Rule 6), excluded from purchase and MSP metrics.
* **`fact_public_prices`**: Daily `min_price`, `modal_price`, `max_price` (₹/qtl), and `arrivals` (standardized unit) for Soybean at Indore and Dewas APMCs, tagged with `source_name`, `download_date`, and `is_missing_day`.
* **`quarantine_rows`**: Exact duplicates, test rows, and rows with critical unparseable values, each tagged with `source_file`, `source_row_num`, and `quarantine_reason`.
* **`audit_row_reconciliation`**: Monthly summary proving that:

  $$
  \text{Raw File Rows} = \text{Loaded Clean} + \text{Loaded with Stated Correction} + \text{Sales Context} + \text{Quarantined}
  $$

## 4. Row Accounting & Cleaning Rules

Every single row of the 4,267 rows across the 12 monthly files is assigned a `row_status` (`LOADED`, `LOADED_CORRECTED`, `CONTEXT_SALE`, or `QUARANTINED`) and a `correction_note` / `quarantine_reason`:

1. **Dates (`TXN_DATE`)**: Multi-format parser (`YYYY-MM-DD`, `DD-MM-YYYY`, `DD/MM/YY`) standardized to ISO `YYYY-MM-DD`; logged as `LOADED_CORRECTED` if reformatted.
2. **Transaction Type (`TYPE`)**: `PUR`, `Purchase`, `Kharidi` $\rightarrow$ `Purchase`. `Meal Sale`, `Oil Sale` $\rightarrow$ `fact_sales_context`.
3. **Quantities (`QTY`, `UNIT`) — Rule 1**:
   * `Qtl`: $\text{qty\_qtl} = \text{QTY}$
   * `Kg`: $\text{qty\_qtl} = \text{QTY} / 100$
   * `Bag` (60 kg): $\text{qty\_qtl} = (\text{QTY} \times 60) / 100$
4. **Rates (`RATE`) — Rule 2**:
   * If $\text{RATE} < 100$: treated as ₹/kg $\rightarrow \text{rate\_per\_qtl} = \text{RATE} \times 100$ (flagged as `LOADED_CORRECTED`).
   * Otherwise: treated as ₹/qtl.
5. **Varieties (`VARIETY`) — Separate Yellow & Black**:
   * `Yellow`, `Soyabean`, `SOYA`, `JS-9560` $\rightarrow$ `variety_group = 'Yellow'`.
   * `Black`, `Kali soya` $\rightarrow$ `variety_group = 'Black'`.
   * **Separation Rule:** `Black` soybean is **never** compared against `Yellow` soybean prices, the Indore Yellow modal price, or the Yellow MSP. It is reported in its own separate section/view.
6. **Quality (`MOISTURE`, `FOREIGN_MATTER`) & `"wet"` / `"dagi"` Rules**:
   * Strip `%` symbols and parse numeric values to float.
   * **`"wet"` Moisture Rule (Built in Code):** Any row with `MOISTURE = "wet"` (case-insensitive) is deterministically assigned $\text{moisture\_pct} = 14.0$, marked `row_status = 'LOADED_CORRECTED'`, and flagged with `is_moisture_imputed = TRUE` (and `correction_note = 'Moisture "wet" set to 14%'`).
   * **`"dagi"` Classification Rule (Built in Code):** `"dagi"` is **not** treated as a quality grade in standard measures. Any row tagged `"dagi"` is classified as `faq_grade = 'Below FAQ'` and separated from standard FAQ quality-grade comparisons.
   * Blank moisture/FM or `"high"` FM values are flagged and documented in the Data Quality Note.
7. **Duplicates & Test Rows**: Exact duplicates and identifiable test entries are moved to `quarantine_rows` and listed in the Data Quality Note.

## 5. Automated Validation Checks

Pandera checks execute automatically on every pipeline run. A failed structural or critical check halts execution with a clear error message:

* **Client File Checks:**
  * Row count reconciliation per monthly file matches raw file count exactly.
  * `TXN_DATE` within `2025-12-01` to `2026-11-30`.
  * `qty_qtl > 0` and `rate_per_qtl > 0` for all loaded purchases.
  * `moisture_pct` within $[0, 40]$ and `fm_pct` within $[0, 25]$ (when numeric).
  * `is_moisture_imputed = TRUE` whenever raw `MOISTURE` was `"wet"`.
  * `"dagi"` rows strictly assigned `faq_grade = 'Below FAQ'` and excluded from FAQ grade measures.
  * Zero PII check: Automated regex/column scan verifying no `PARTY_NAME`, `MOBILE`, or 10-digit phone patterns exist in processed Parquet files, logs, or outputs.
* **Public Market Data Checks:**
  * Unique grain: one row per `(market, variety, date)`.
  * Price sanity: $0 < \text{min\_price} \le \text{modal\_price} \le \text{max\_price}$.
  * Unit check: all prices verified in ₹/quintal; arrival units explicitly standardized.

## 6. Business Measures (Single Source of Truth)

Each measure is defined once in `sql/measures.sql` and consumed identically by the Streamlit dashboard and Findings Report. All Yellow vs. Mandi comparisons filter to `variety_group = 'Yellow'` and `faq_grade = 'FAQ'`. `Black` soybean and `Below FAQ` (`"dagi"`) lots are displayed separately.

### 6.1 Standard Quality Adjustment (Rule 3 — Applied to BOTH Gate and Mandi)

Baseline: $10\%$ Moisture, $2\%$ Foreign Matter (FM). Each **full** $1\%$ above either threshold deducts $1\%$ off the weight:

$$
\text{deduction\_pct} = \lfloor \max(0, \text{moisture\_pct} - 10) \rfloor + \lfloor \max(0, \text{fm\_pct} - 2) \rfloor
$$

$$
\text{std\_weight\_qtl} = \text{qty\_qtl} \times \left(1 - \frac{\text{deduction\_pct}}{100}\right)
$$

$$
\text{std\_price\_per\_qtl} = \frac{\text{total\_amount\_paid}}{\text{std\_weight\_qtl}}
$$

*Deduction Audit (R17):* Compare recorded ledger deductions against Rule 3 and list all variance rows.

### 6.2 Gate vs. Mandi Landed Cost (Rule 4 — Fair Basis for Both Sides)

Both sides start from the **same standard quality basis** ($\text{std\_price\_per\_qtl}$ from Rule 3), with every cost component stored and displayed as its own line item:

* **Plant Gate Landed Cost (₹/qtl):**
  * Base Standard-Quality Price: $\text{std\_price\_per\_qtl}$
  * Agent Commission (own line item): $+ ₹15 / \text{qtl}$
  * Mandi Fee: $₹0$
  * Transport: $₹0$

  $$
  \text{gate\_landed\_cost\_per\_qtl} = \text{std\_price\_per\_qtl} + 15
  $$

* **Indore Mandi Landed Cost (₹/qtl):**
  * Base Standard-Quality Price: $\text{std\_price\_per\_qtl}$
  * Mandi Fee (1.5% of value): $+ (0.015 \times \text{std\_price\_per\_qtl})$
  * Transport (Indore): $+ ₹40 / \text{qtl}$
  * Agent Commission: $₹0$

  $$
  \text{indore\_mandi\_landed\_cost\_per\_qtl} = \text{std\_price\_per\_qtl} + (0.015 \times \text{std\_price\_per\_qtl}) + 40
  $$

* **Dewas Mandi Landed Cost (₹/qtl):**
  * Base Standard-Quality Price: $\text{std\_price\_per\_qtl}$
  * Mandi Fee (1.5% of value): $+ (0.015 \times \text{std\_price\_per\_qtl})$
  * Transport (Dewas): $+ ₹60 / \text{qtl}$
  * Agent Commission: $₹0$

  $$
  \text{dewas\_mandi\_landed\_cost\_per\_qtl} = \text{std\_price\_per\_qtl} + (0.015 \times \text{std\_price\_per\_qtl}) + 60
  $$

### 6.3 Other Core Measures

1. **Price vs. Indore Modal Benchmark (R12 — Yellow FAQ only):**
   $$
   \text{spread\_vs\_indore\_modal} = \text{landed\_cost\_per\_qtl} - \text{indore\_modal\_price}
   $$
2. **Below-MSP Share by Week (R14, Rule 5 — Yellow only):**
   Percentage of Yellow purchase volume (and row count) where $\text{rate\_per\_qtl} < \text{published\_MSP}$, grouped by ISO week, with every below-MSP transaction listed.
3. **Black Soybean Summary (Separate View):**
   Volume (qtl), average rate, standard-quality price, and landed cost for `Black` / `Kali soya` shown in its own dedicated table and dashboard panel.
4. **Days to Pay Farmers (R15):**
   Difference in days between `TXN_DATE` and payment date (where present in the ledger exports).
5. **Gate vs. Mandi Quality by Week (R18):**
   Weighted average Moisture % and FM % by buy point and week (with imputed `"wet"` rows clearly flagged).

## 7. Public Market Data Sourcing

* **Primary Source:** CEDA Agri Market Data (Ashoka University, `agmarknet.ceda.ashoka.edu.in`) for Madhya Pradesh — Soybean (`Indore` and `Dewas` APMCs), covering `2025-12-01` to the latest available monthly update.
* **Gap-Filling & Verification:** Original Agmarknet portal (`agmarknet.gov.in`) for the most recent weeks not yet in CEDA, and `data.gov.in` ("Variety-wise Daily Market Prices") for spot verification.
* **Governance:** Raw downloaded files are saved with download dates in filenames, never opened or re-saved in Excel, and never edited by hand. Every market name mapping and every missing day (holidays, strikes, reporting gaps) is explicitly logged. Missing days are **never silently filled**.

## 8. Measurable Non-Functional Targets

* **Dashboard Performance:** Initial load and filter updates in $< 5$ seconds on a standard laptop; responsive layout tested at mobile viewport width ($375\text{px}$) for the MD.
* **Reproducibility:** One command (`docker compose up --build` or `make rebuild`) reproduces all Parquet tables, DuckDB views, reconciliation logs, and tests on a clean machine.
* **Determinism:** Running the pipeline twice on a clean machine produces identical tables and row counts.

## 9. Risks, Assumptions & Mitigations

*All approved rules and assumptions are recorded in `docs/decision_log.md`.*

| Risk / Item | Status | Handling / Mitigation |
| ----- | ----- | ----- |
| **Moisture `"wet"`** | **Resolved (Client Ruling)** | Built in code as $14\%$ moisture + `is_moisture_imputed = TRUE` flag. |
| **Black Soybean** | **Resolved (Client Ruling)** | Shown separately; never compared against Yellow modal price or Yellow MSP. |
| **Agent Commission** | **Resolved (Client Ruling)** | ₹15/qtl applied on the **Gate side** and shown as its own line item. |
| **`"dagi"` Rows** | **Resolved (Client Ruling)** | Graded as `Below FAQ`; excluded from standard FAQ quality-grade measures. |
| **Blank `MARKET` & `"Indore"` labels** | **Assumption Logged** | `"Own plant"` $\rightarrow$ `Plant Gate`; `"Indore"` $\rightarrow$ `Indore Mandi`; blank `MARKET` quarantined unless confirmed. |
| **Two Kharif MSP Seasons** | **Assumption Logged** | KMS 2025–26 (₹5,328/qtl) for Dec 2025–Sep 2026; KMS 2026–27 (₹5,708/qtl) for Oct–Nov 2026 in `dim_calendar`. |
| **Missing Agmarknet Days** | **Governance Rule** | All missing days logged; never silently filled. Carry-forward only if explicitly approved and counted. |
| **PII Leakage** | **Zero Tolerance** | Raw files excluded from Git; farmer names/phones replaced with codes at ingestion; automated PII scan in CI. |