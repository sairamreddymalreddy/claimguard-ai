import duckdb

from config import APP_DUCKDB, PROCESSED_DIR, MIN_PATIENTS, MIN_CLAIM_LINES, MIN_PAID_AMOUNT


def main():
    if not APP_DUCKDB.exists():
        raise FileNotFoundError(
            f"Could not find {APP_DUCKDB}. Run python src/prepare_tables.py first."
        )

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(APP_DUCKDB.as_posix())

    print("Creating provider feature table...")

    con.execute("DROP TABLE IF EXISTS provider_features")

    con.execute(
        f"""
        CREATE TABLE provider_features AS
        WITH base AS (
            SELECT
                *,
                claim_lines / NULLIF(patients, 0) AS claims_per_patient,
                paid_amount / NULLIF(claim_lines, 0) AS paid_per_claim_line,
                paid_amount / NULLIF(patients, 0) AS paid_per_patient
            FROM provider_hcpcs
            WHERE
                patients >= {MIN_PATIENTS}
                AND claim_lines >= {MIN_CLAIM_LINES}
                AND paid_amount >= {MIN_PAID_AMOUNT}
        ),
        provider_totals AS (
            SELECT
                provider_npi,
                SUM(paid_amount) AS provider_total_paid
            FROM base
            GROUP BY provider_npi
        )
        SELECT
            b.*,
            pt.provider_total_paid,
            b.paid_amount / NULLIF(pt.provider_total_paid, 0) AS code_payment_share
        FROM base b
        JOIN provider_totals pt
            USING (provider_npi)
        """
    )

    print("Creating peer baselines by HCPCS...")

    con.execute("DROP TABLE IF EXISTS hcpcs_peer_baselines")

    con.execute(
        """
        CREATE TABLE hcpcs_peer_baselines AS
        SELECT
            hcpcs_code,
            COUNT(*) AS peer_count,

            MEDIAN(claims_per_patient) AS med_claims_per_patient,
            AVG(claims_per_patient) AS avg_claims_per_patient,
            STDDEV_SAMP(claims_per_patient) AS sd_claims_per_patient,

            MEDIAN(paid_per_claim_line) AS med_paid_per_claim_line,
            AVG(paid_per_claim_line) AS avg_paid_per_claim_line,
            STDDEV_SAMP(paid_per_claim_line) AS sd_paid_per_claim_line,

            MEDIAN(paid_per_patient) AS med_paid_per_patient,
            AVG(paid_per_patient) AS avg_paid_per_patient,
            STDDEV_SAMP(paid_per_patient) AS sd_paid_per_patient
        FROM provider_features
        GROUP BY hcpcs_code
        HAVING COUNT(*) >= 20
        """
    )

    print("Scoring provider-HCPCS findings...")

    con.execute("DROP TABLE IF EXISTS provider_risk_findings")

    con.execute(
        """
        CREATE TABLE provider_risk_findings AS
        WITH scored AS (
            SELECT
                f.*,
                p.peer_count,

                f.claims_per_patient / NULLIF(p.med_claims_per_patient, 0)
                    AS claims_per_patient_ratio,

                f.paid_per_claim_line / NULLIF(p.med_paid_per_claim_line, 0)
                    AS paid_per_claim_line_ratio,

                f.paid_per_patient / NULLIF(p.med_paid_per_patient, 0)
                    AS paid_per_patient_ratio,

                (f.claims_per_patient - p.avg_claims_per_patient)
                    / NULLIF(p.sd_claims_per_patient, 0)
                    AS claims_per_patient_z,

                (f.paid_per_claim_line - p.avg_paid_per_claim_line)
                    / NULLIF(p.sd_paid_per_claim_line, 0)
                    AS paid_per_claim_line_z,

                (f.paid_per_patient - p.avg_paid_per_patient)
                    / NULLIF(p.sd_paid_per_patient, 0)
                    AS paid_per_patient_z
            FROM provider_features f
            JOIN hcpcs_peer_baselines p
                ON f.hcpcs_code = p.hcpcs_code
        )
        SELECT
            *,
            CASE
                WHEN claims_per_patient_ratio >= 5 THEN 25
                WHEN claims_per_patient_ratio >= 3 THEN 18
                WHEN claims_per_patient_ratio >= 2 THEN 10
                ELSE 0
            END AS utilization_points,

            CASE
                WHEN paid_per_claim_line_ratio >= 4 THEN 25
                WHEN paid_per_claim_line_ratio >= 2.5 THEN 18
                WHEN paid_per_claim_line_ratio >= 1.75 THEN 10
                ELSE 0
            END AS payment_line_points,

            CASE
                WHEN paid_per_patient_ratio >= 4 THEN 20
                WHEN paid_per_patient_ratio >= 2.5 THEN 14
                WHEN paid_per_patient_ratio >= 1.75 THEN 8
                ELSE 0
            END AS payment_patient_points,

            CASE
                WHEN code_payment_share >= 0.85 THEN 15
                WHEN code_payment_share >= 0.70 THEN 10
                WHEN code_payment_share >= 0.50 THEN 5
                ELSE 0
            END AS concentration_points,

            CASE
                WHEN claims_per_patient_z >= 4
                  OR paid_per_claim_line_z >= 4
                  OR paid_per_patient_z >= 4 THEN 15
                WHEN claims_per_patient_z >= 3
                  OR paid_per_claim_line_z >= 3
                  OR paid_per_patient_z >= 3 THEN 10
                WHEN claims_per_patient_z >= 2
                  OR paid_per_claim_line_z >= 2
                  OR paid_per_patient_z >= 2 THEN 5
                ELSE 0
            END AS zscore_points
        FROM scored
        """
    )

    print("Creating provider-level risk scores...")

    con.execute("DROP TABLE IF EXISTS provider_risk_scores")

    con.execute(
        """
        CREATE TABLE provider_risk_scores AS
        SELECT
            provider_npi,
            ANY_VALUE(billing_npi) AS billing_npi,
            ANY_VALUE(servicing_npi) AS servicing_npi,
            COUNT(DISTINCT hcpcs_code) AS hcpcs_codes_flagged,
            SUM(paid_amount) AS analyzed_paid_amount,

            MAX(
                utilization_points
                + payment_line_points
                + payment_patient_points
                + concentration_points
                + zscore_points
            ) AS max_line_risk_score,

            SUM(
                utilization_points
                + payment_line_points
                + payment_patient_points
                + concentration_points
                + zscore_points
            ) AS total_risk_points,

            LEAST(
                100,
                MAX(
                    utilization_points
                    + payment_line_points
                    + payment_patient_points
                    + concentration_points
                    + zscore_points
                )
                + LEAST(20, COUNT(DISTINCT hcpcs_code) * 2)
            ) AS risk_score
        FROM provider_risk_findings
        GROUP BY provider_npi
        HAVING risk_score > 0
        ORDER BY risk_score DESC, total_risk_points DESC
        """
    )

    print("Exporting outputs...")

    con.execute(
        """
        COPY provider_risk_scores
        TO 'data/processed/provider_risk_scores.parquet'
        (FORMAT PARQUET)
        """
    )

    con.execute(
        """
        COPY (
            SELECT *
            FROM provider_risk_findings
            WHERE
                utilization_points
                + payment_line_points
                + payment_patient_points
                + concentration_points
                + zscore_points > 0
            ORDER BY
                utilization_points
                + payment_line_points
                + payment_patient_points
                + concentration_points
                + zscore_points DESC
        )
        TO 'data/processed/top_provider_findings.parquet'
        (FORMAT PARQUET)
        """
    )

    print("Done. Risk scores created.")


if __name__ == "__main__":
    main()