import duckdb

from config import (
    RAW_DUCKDB,
    APP_DUCKDB,
    SOURCE_TABLE,
    COLUMN_MAP,
    PROCESSED_DIR,
    DEMO_MODE,
    DEMO_START_MONTH,
    DEMO_ROW_LIMIT,
)


def col(name: str) -> str:
    return COLUMN_MAP[name]


def main():
    if not RAW_DUCKDB.exists():
        raise FileNotFoundError(f"Could not find raw DuckDB file at {RAW_DUCKDB}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    app_con = duckdb.connect(APP_DUCKDB.as_posix())

    # Attach the downloaded DuckDB file as rawdb.
    app_con.execute(f"ATTACH '{RAW_DUCKDB.as_posix()}' AS rawdb")

    print("Creating normalized Medicaid base table...")

    app_con.execute("DROP TABLE IF EXISTS medicaid_base")

    # Base filters used for both demo and full mode.
    where_sql = f"""
        WHERE
            COALESCE({col('billing_npi')}, {col('servicing_npi')}) IS NOT NULL
            AND {col('hcpcs_code')} IS NOT NULL
            AND {col('patient_count')} IS NOT NULL
            AND {col('claim_lines')} IS NOT NULL
            AND {col('paid_amount')} IS NOT NULL
    """

    # Demo mode makes development much faster.
    if DEMO_MODE:
        where_sql += f"""
            AND {col('month')} >= '{DEMO_START_MONTH}'
        """
        limit_sql = f"LIMIT {DEMO_ROW_LIMIT}"
        print(f"DEMO_MODE is ON: using rows from {DEMO_START_MONTH} with limit {DEMO_ROW_LIMIT:,}")
    else:
        limit_sql = ""
        print("DEMO_MODE is OFF: using full dataset")

    app_con.execute(
        f"""
        CREATE TABLE medicaid_base AS
        SELECT
            CAST(COALESCE({col('billing_npi')}, {col('servicing_npi')}) AS VARCHAR) AS provider_npi,
            CAST({col('billing_npi')} AS VARCHAR) AS billing_npi,
            CAST({col('servicing_npi')} AS VARCHAR) AS servicing_npi,
            CAST({col('hcpcs_code')} AS VARCHAR) AS hcpcs_code,
            CAST({col('month')} AS VARCHAR) AS claim_month,
            TRY_CAST({col('patient_count')} AS DOUBLE) AS patient_count,
            TRY_CAST({col('claim_lines')} AS DOUBLE) AS claim_lines,
            TRY_CAST({col('paid_amount')} AS DOUBLE) AS paid_amount
        FROM rawdb.{SOURCE_TABLE}
        {where_sql}
        {limit_sql}
        """
    )

    print("Creating provider-HCPCS aggregate table...")

    app_con.execute("DROP TABLE IF EXISTS provider_hcpcs")

    app_con.execute(
        """
        CREATE TABLE provider_hcpcs AS
        SELECT
            provider_npi,
            ANY_VALUE(billing_npi) AS billing_npi,
            ANY_VALUE(servicing_npi) AS servicing_npi,
            hcpcs_code,
            COUNT(*) AS months_observed,
            SUM(COALESCE(patient_count, 0)) AS patients,
            SUM(COALESCE(claim_lines, 0)) AS claim_lines,
            SUM(COALESCE(paid_amount, 0)) AS paid_amount,
            MIN(claim_month) AS first_month,
            MAX(claim_month) AS last_month
        FROM medicaid_base
        GROUP BY
            provider_npi,
            hcpcs_code
        """
    )

    print("Exporting provider_hcpcs.parquet...")

    app_con.execute(
        """
        COPY provider_hcpcs
        TO 'data/processed/provider_hcpcs.parquet'
        (FORMAT PARQUET)
        """
    )

    base_count = app_con.execute("SELECT COUNT(*) FROM medicaid_base").fetchone()[0]
    agg_count = app_con.execute("SELECT COUNT(*) FROM provider_hcpcs").fetchone()[0]

    print("Done.")
    print(f"Rows in medicaid_base: {base_count:,}")
    print(f"Rows in provider_hcpcs: {agg_count:,}")
    print(f"App database created at: {APP_DUCKDB}")


if __name__ == "__main__":
    main()