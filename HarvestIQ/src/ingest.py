from pathlib import Path
import duckdb
import pandas as pd


def anonymize_farmers(df: pd.DataFrame) -> pd.DataFrame:
    # Normalize PII in memory only (never log or print)
    name_norm = df["PARTY_NAME"].fillna("").astype(str).str.strip().str.lower()
    mobile_norm = df["MOBILE"].fillna("").astype(str).str.replace(r"\D", "", regex=True)
    party_key = name_norm + "|" + mobile_norm

    # Sort unique keys so codes (F001, F002...) are identical across re-runs
    unique_keys = sorted(party_key.unique())
    code_map = {k: f"F{i:03d}" for i, k in enumerate(unique_keys, start=1)}

    df["farmer_code"] = party_key.map(code_map)
    return df.drop(columns=["PARTY_NAME", "MOBILE"], errors="ignore")


def main() -> None:
    raw_dir = Path("data/raw")
    csv_files = sorted(raw_dir.rglob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {raw_dir.resolve()}")

    frames = []
    for path in csv_files:
        df = pd.read_csv(path, dtype=str)
        df["source_file"] = path.name
        df["row_num"] = range(1, len(df) + 1)
        frames.append(df)

    combined = pd.concat(frames, ignore_index=True)
    anonymized = anonymize_farmers(combined)

    Path("data").mkdir(parents=True, exist_ok=True)
    con = duckdb.connect("data/harvestiq.duckdb")
    con.execute("CREATE OR REPLACE TABLE raw_purchases_anonymized AS SELECT * FROM anonymized")

    total = con.execute("SELECT COUNT(*) FROM raw_purchases_anonymized").fetchone()[0]
    print(f"Loaded {len(csv_files)} files ({total} rows) into raw_purchases_anonymized.")


if __name__ == "__main__":
    main()