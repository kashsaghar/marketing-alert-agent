"""Loads marketing metrics into a pandas DataFrame.

Tries Google Sheets (via gspread + a service account) first. If the
required .env settings are missing, or the point is not configured, or
anything about the Sheets connection fails, falls back to the local
data/clients.csv so the rest of the pipeline can run without credentials.
"""
import os

import pandas as pd
from dotenv import load_dotenv

load_dotenv()

CSV_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "clients.csv")

REQUIRED_COLUMNS = ["date", "client", "ad_spend", "leads", "website_visits"]


def _load_from_sheet() -> pd.DataFrame | None:
    """Reads the configured Google Sheet. Returns None if Sheets isn't configured."""
    creds_path = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON")
    sheet_id = os.getenv("GOOGLE_SHEET_ID")
    if not creds_path or not sheet_id or not os.path.exists(creds_path):
        return None

    import gspread  # imported lazily so the package isn't required for the CSV fallback

    gc = gspread.service_account(filename=creds_path)
    sheet = gc.open_by_key(sheet_id).sheet1
    records = sheet.get_all_records()
    return pd.DataFrame(records)


def load_data() -> pd.DataFrame:
    """Returns a DataFrame with columns: date, client, ad_spend, leads, website_visits."""
    try:
        df = _load_from_sheet()
    except Exception as e:
        print(f"Could not read Google Sheet, falling back to CSV: {e}")
        df = None

    if df is None:
        df = pd.read_csv(CSV_PATH)

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Data source is missing required columns: {missing}")

    df["date"] = pd.to_datetime(df["date"])
    for col in ["ad_spend", "leads", "website_visits"]:
        df[col] = pd.to_numeric(df[col])

    df = df.sort_values(["client", "date"]).reset_index(drop=True)
    return df


if __name__ == "__main__":
    data = load_data()
    print(data.head())
    print(f"\n{len(data)} rows, clients: {sorted(data['client'].unique())}")
