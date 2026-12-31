import re
from pathlib import Path
import duckdb

con = duckdb.connect("data/harvestiq.duckdb", read_only=True)

# 1. Confirm no PII columns exist in clean_purchases
cols = {r[0].upper() for r in con.execute("DESCRIBE clean_purchases").fetchall()}
pii_cols = {"PARTY_NAME", "MOBILE", "PHONE", "ADDRESS"} & cols
assert not pii_cols, f"FAIL: PII columns found in clean_purchases: {pii_cols}"

# 2. Confirm every farmer_code matches F001 format
bad_codes = con.execute("""
    SELECT COUNT(*) FROM clean_purchases
    WHERE farmer_code IS NULL OR NOT regexp_matches(farmer_code, '^F[0-9]{3,}$')
""").fetchone()[0]
assert bad_codes == 0, f"FAIL: Found {bad_codes} invalid farmer_code values"

# 3. Scan repo code/docs/sql for any 10-digit Indian mobile numbers
phone_pattern = re.compile(r"\b[6-9][0-9]{9}\b")
leaks = []
for folder in ["src", "sql", "docs", "tests"]:
    p = Path(folder)
    if p.exists():
        for file in p.rglob("*"):
            if file.is_file():
                text = file.read_text(encoding="utf-8", errors="ignore")
                if phone_pattern.search(text):
                    leaks.append(str(file))

assert not leaks, f"FAIL: Possible phone numbers found in: {leaks}"
print("PASS: Zero PII columns, valid F-codes, and no phone numbers in repo files.")