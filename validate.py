from pathlib import Path
import pandas as pd

here = Path(__file__).parent
folder = here / "data" / "raw"


def blank(s):
    return s == ""


def not_in(s, allowed):
    return ~s.str.lower().isin([a.lower() for a in allowed])


def to_date(s):
    # try each date style found in the files (day comes before month)
    result = pd.Series(pd.NaT, index=s.index)
    for style in ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%d-%b-%y"]:
        result = result.fillna(pd.to_datetime(s, format=style, errors="coerce"))
    return result


def bad_number(s):
    return ~(pd.to_numeric(s, errors="coerce") > 0)


def bad_percent(s):
    # "13%" is fine; blank, "wet" and "high" are unknown, not wrong
    unknown = s.str.lower().isin(["", "wet", "high"])
    number = pd.to_numeric(s.str.rstrip("%"), errors="coerce")
    return ~unknown & ~number.between(0, 100)


def check_columns(d):
    start, end = pd.Timestamp("2025-12-01"), pd.Timestamp("2026-11-30")
    sale = d["TYPE"].str.contains("Sale")
    txn_date = to_date(d["TXN_DATE"])
    pay_date = to_date(d["PAY_DATE"])
    return {
        "TXN_NO": blank(d["TXN_NO"]),
        "TXN_DATE": ~txn_date.between(start, end),
        "TYPE": not_in(d["TYPE"], ["Purchase", "PUR", "Kharidi", "Sale",
                                   "Meal Sale", "Oil Sale"]),
        "PARTY_CODE": blank(d["PARTY_CODE"]),
        "PARTY_NAME": blank(d["PARTY_NAME"]),
        "MOBILE": ~blank(d["MOBILE"]) & ~d["MOBILE"].str.fullmatch(r"\d{10}"),
        "VILLAGE": d["VILLAGE"].str.fullmatch(r"\d+"),
        "VARIETY": not_in(d["VARIETY"], ["Kali soya", "Black", "SOYA", "Yellow",
                                         "Soybean Yellow", "Soyabean", "JS-9560"]),
        "GRADE": not_in(d["GRADE"], ["", "FAQ", "Good", "A", "B", "Below FAQ",
                                     "Damaged", "Kachra"]),
        "QTY": bad_number(d["QTY"]),
        "UNIT": not_in(d["UNIT"], ["Qtl", "Bag", "Kg"]),
        "RATE": bad_number(d["RATE"]),
        "AMOUNT": bad_number(d["AMOUNT"]),
        "MARKET": ~sale & not_in(d["MARKET"], ["Plant gate", "Indore mandi",
                                               "Dewas mandi"]),
        "PAY_DATE": ~blank(d["PAY_DATE"]) & (pay_date.isna() | (pay_date < txn_date)),
        "REMARKS": d["REMARKS"].str.contains(r"\d{10}"),
        "MOISTURE": bad_percent(d["MOISTURE"]),
        "FOREIGN_MATTER": bad_percent(d["FOREIGN_MATTER"]),
    }


files = sorted(folder.glob("MSP_soybean_*.csv"))
if len(files) != 12:
    raise SystemExit(f"Expected 12 files in {folder}, found {len(files)}")

tables = []
for file in files:
    data = pd.read_csv(file, dtype=str, keep_default_na=False)
    print(f"\n{file.name} - rows: {len(data)}")
    for column, failed in check_columns(data).items():
        count = int(failed.sum())
        result = "PASS" if count == 0 else f"CHECK ({count} rows)"
        print(f"   {column:<15} {result}")
    data.insert(0, "FILE", file.name)
    data.insert(1, "LINE", data.index + 2)  # line 1 is the header
    tables.append(data)

everything = pd.concat(tables, ignore_index=True)

# exact duplicates: every original column is the same (the first one is kept)
duplicate = everything.drop(columns=["FILE", "LINE"]).duplicated()
test = everything["PARTY_NAME"].str.contains(r"\btest|\bdummy", case=False)

listed = everything.loc[duplicate | test, ["FILE", "LINE", "TXN_NO"]].copy()
listed["REASON"] = ""
listed.loc[duplicate, "REASON"] = "exact duplicate of an earlier row"
listed.loc[test, "REASON"] = "test row (name field marked as test)"
listed.to_csv(here / "duplicates_and_test_rows.csv", index=False)

print(f"\nTotal rows: {len(everything)}")
print(f"Exact duplicates: {int(duplicate.sum())}, test rows: {int(test.sum())}")
print(f"Rows listed in duplicates_and_test_rows.csv: {len(listed)}")
