## Standard Quantity Unit & Conversion Rules
* **Client Standard Unit (per BRD):** Quintal (`Qtl`)
* **Other Units Found in Monthly Files & Conversion Rules:**
  * `kg` / `kgs` / `kilogram` → `qty / 100` = `Qtl`
  * `bag` / `bags` → `(qty * 60) / 100` = `Qtl` *(Rule 1: 1 bag = 60 kg)*
  * `qtl` / `quintal` / `quintals` → `qty` (no conversion)
* **Rate Standardization (Rule 2):** Rates `< 100` (per kg) are multiplied by `100` to convert to per-quintal (`rate_per_qtl`).