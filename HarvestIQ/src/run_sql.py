from pathlib import Path
import duckdb

Path("data").mkdir(parents=True, exist_ok=True)
con = duckdb.connect("data/harvestiq.duckdb")

sql_files = sorted(Path("sql").glob("*.sql"))
if not sql_files:
    raise FileNotFoundError("No .sql files found in the sql/ folder.")

for sql_file in sql_files:
    print(f"Running {sql_file.name}...")
    con.execute(sql_file.read_text(encoding="utf-8"))

print("\n--- Row Accounting Summary ---")
for row in con.execute("""
    SELECT row_status, COUNT(*) AS cnt
    FROM raw_purchases_anonymized
    GROUP BY ROLLUP(row_status)
    ORDER BY row_status NULLS LAST
""").fetchall():
    print(f"{row[0] or 'TOTAL':<25} {row[1]}")

print("\n--- Clean Units Check ---")
print(con.execute("SELECT DISTINCT unit, COUNT(*) FROM clean_purchases GROUP BY 1").fetchall())