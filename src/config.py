from pathlib import Path

RAW_DUCKDB = Path("data/raw/medicaid_provider_spending.duckdb")
APP_DUCKDB = Path("data/claimguard.duckdb")
PROCESSED_DIR = Path("data/processed")

SOURCE_TABLE = "dataset"

COLUMN_MAP = {
    "billing_npi": "BILLING_PROVIDER_NPI_NUM",
    "servicing_npi": "SERVICING_PROVIDER_NPI_NUM",
    "hcpcs_code": "HCPCS_CODE",
    "month": "CLAIM_FROM_MONTH",
    "patient_count": "TOTAL_PATIENTS",
    "claim_lines": "TOTAL_CLAIM_LINES",
    "paid_amount": "TOTAL_PAID",
}

# Minimum volume filters to reduce noise from very small providers.
MIN_PATIENTS = 10
MIN_CLAIM_LINES = 20
MIN_PAID_AMOUNT = 1000

# Demo-speed settings.
# Set DEMO_MODE = True for hackathon development.
# Set DEMO_MODE = False later to run the full dataset.
DEMO_MODE = True

# Use recent data only for the demo run.
DEMO_START_MONTH = "2023-01"

# Limit rows for fast processing.
# You can increase this to 2_000_000 or 5_000_000 if your laptop handles it.
DEMO_ROW_LIMIT = 1_000_000