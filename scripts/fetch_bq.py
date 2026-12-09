"""Run the SQL in sql/ against BigQuery and save results to data/.

Setup (once):
    gcloud auth application-default login
    # create a project in the BigQuery sandbox (no billing needed) and note its ID

Usage:
    python scripts/fetch_bq.py --project YOUR_PROJECT_ID check      # sql/00_channel_check.sql -> prints table
    python scripts/fetch_bq.py --project YOUR_PROJECT_ID sessions   # sql/01_sessions.sql -> data/sessions.parquet
"""
import argparse
from pathlib import Path

from google.cloud import bigquery

ROOT = Path(__file__).resolve().parents[1]


def run(client: bigquery.Client, sql_file: str):
    sql = (ROOT / "sql" / sql_file).read_text()
    job = client.query(sql)
    df = job.result().to_dataframe()
    gb = (job.total_bytes_processed or 0) / 1e9
    print(f"{sql_file}: {len(df):,} rows, {gb:.2f} GB scanned")
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True, help="GCP project ID used to bill/run the query")
    ap.add_argument("what", choices=["check", "sessions"])
    a = ap.parse_args()
    client = bigquery.Client(project=a.project)

    if a.what == "check":
        df = run(client, "00_channel_check.sql")
        print(df.to_string(index=False))
        (ROOT / "data").mkdir(exist_ok=True)
        df.to_csv(ROOT / "data" / "channel_check.csv", index=False)
    else:
        df = run(client, "01_sessions.sql")
        (ROOT / "data").mkdir(exist_ok=True)
        df.to_parquet(ROOT / "data" / "sessions.parquet", index=False)
        print("saved data/sessions.parquet")


if __name__ == "__main__":
    main()
