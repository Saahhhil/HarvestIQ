import duckdb


def test_row_accounting_reconciles():
    con = duckdb.connect("data/harvestiq.duckdb", read_only=True)
    total_raw = con.execute("SELECT COUNT(*) FROM raw_purchases_anonymized").fetchone()[0]
    blanks = con.execute("""
        SELECT COUNT(*) FROM raw_purchases_anonymized
        WHERE row_status IS NULL OR TRIM(row_status) = ''
    """).fetchone()[0]
    clean_cnt = con.execute("SELECT COUNT(*) FROM clean_purchases").fetchone()[0]
    aside_cnt = con.execute("SELECT COUNT(*) FROM set_aside_rows").fetchone()[0]

    assert blanks == 0, f"Found {blanks} rows with blank row_status"
    assert clean_cnt + aside_cnt == total_raw, (
        f"Counts do not reconcile: {clean_cnt} + {aside_cnt} != {total_raw}"
    )


def test_single_unit_and_farmer_codes():
    con = duckdb.connect("data/harvestiq.duckdb", read_only=True)

    units = [r[0] for r in con.execute("SELECT DISTINCT unit FROM clean_purchases").fetchall()]
    assert units == ["Qtl"], f"Expected only ['Qtl'], got {units}"

    bad_codes = con.execute("""
        SELECT COUNT(*) FROM clean_purchases
        WHERE farmer_code IS NULL OR NOT regexp_matches(farmer_code, '^F[0-9]{3,}$')
    """).fetchone()[0]
    assert bad_codes == 0, f"Found {bad_codes} invalid farmer_code values"

    cols = {r[0].upper() for r in con.execute("DESCRIBE clean_purchases").fetchall()}
    assert not ({"PARTY_NAME", "MOBILE", "PHONE", "ADDRESS"} & cols), "PII column leaked!"