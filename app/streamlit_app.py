import sys
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "src"))

from config import APP_DUCKDB
from memo_generator import generate_rule_based_memo


st.set_page_config(
    page_title="ClaimGuard AI",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


st.markdown(
    """
    <style>
    .main {
        background-color: #f7f9fc;
    }

    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
    }

    .hero-card {
        background: linear-gradient(135deg, #111827 0%, #1f2937 55%, #374151 100%);
        padding: 26px;
        border-radius: 22px;
        color: white;
        margin-bottom: 20px;
        box-shadow: 0px 8px 24px rgba(0,0,0,0.15);
    }

    .hero-title {
        font-size: 38px;
        font-weight: 800;
        margin-bottom: 4px;
    }

    .hero-subtitle {
        font-size: 18px;
        color: #d1d5db;
        margin-bottom: 0px;
    }

    .section-card {
        background-color: white;
        padding: 18px;
        border-radius: 18px;
        box-shadow: 0px 4px 16px rgba(0,0,0,0.05);
        border: 1px solid #e5e7eb;
        margin-bottom: 18px;
    }

    div[data-testid="metric-container"] {
        background-color: white;
        border: 1px solid #e5e7eb;
        padding: 16px;
        border-radius: 18px;
        box-shadow: 0px 4px 16px rgba(0,0,0,0.04);
    }

    .small-note {
        color: #6b7280;
        font-size: 13px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def risk_label(score: float) -> str:
    if score >= 70:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


def risk_badge(score: float) -> str:
    label = risk_label(score)
    if label == "High":
        return f"🔴 High ({score:.0f})"
    if label == "Medium":
        return f"🟠 Medium ({score:.0f})"
    return f"🟢 Low ({score:.0f})"


def safe_sql_string(value: str) -> str:
    return str(value).replace("'", "''")


if not APP_DUCKDB.exists():
    st.error(
        "Database not found. Run these commands first:\n\n"
        "`python src/prepare_tables.py`\n\n"
        "`python src/risk_engine.py`"
    )
    st.stop()


con = duckdb.connect(APP_DUCKDB.as_posix(), read_only=True)


@st.cache_data(show_spinner=False)
def load_summary():
    return con.execute(
        """
        SELECT
            COUNT(*) AS providers_flagged,
            SUM(CASE WHEN risk_score >= 70 THEN 1 ELSE 0 END) AS high_risk_providers,
            AVG(risk_score) AS avg_risk_score,
            MAX(risk_score) AS max_risk_score,
            SUM(analyzed_paid_amount) AS total_paid_reviewed
        FROM provider_risk_scores
        """
    ).fetchdf()


@st.cache_data(show_spinner=False)
def load_top_providers(risk_filter, min_paid, limit):
    clauses = []

    if risk_filter == "High":
        clauses.append("risk_score >= 70")
    elif risk_filter == "Medium":
        clauses.append("risk_score >= 40 AND risk_score < 70")
    elif risk_filter == "Low":
        clauses.append("risk_score < 40")

    if min_paid > 0:
        clauses.append(f"analyzed_paid_amount >= {float(min_paid)}")

    where_sql = ""
    if clauses:
        where_sql = "WHERE " + " AND ".join(clauses)

    return con.execute(
        f"""
        SELECT
            provider_npi,
            billing_npi,
            servicing_npi,
            hcpcs_codes_flagged,
            analyzed_paid_amount,
            risk_score,
            total_risk_points
        FROM provider_risk_scores
        {where_sql}
        ORDER BY risk_score DESC, total_risk_points DESC
        LIMIT {int(limit)}
        """
    ).fetchdf()


@st.cache_data(show_spinner=False)
def load_provider_findings(provider_npi):
    provider_npi = safe_sql_string(provider_npi)

    return con.execute(
        f"""
        SELECT
            provider_npi,
            billing_npi,
            servicing_npi,
            hcpcs_code,
            patients,
            claim_lines,
            paid_amount,
            months_observed,
            first_month,
            last_month,
            claims_per_patient,
            paid_per_claim_line,
            paid_per_patient,
            code_payment_share,
            claims_per_patient_ratio,
            paid_per_claim_line_ratio,
            paid_per_patient_ratio,
            claims_per_patient_z,
            paid_per_claim_line_z,
            paid_per_patient_z,
            utilization_points,
            payment_line_points,
            payment_patient_points,
            concentration_points,
            zscore_points,
            (
                utilization_points
                + payment_line_points
                + payment_patient_points
                + concentration_points
                + zscore_points
            ) AS line_risk_score
        FROM provider_risk_findings
        WHERE provider_npi = '{provider_npi}'
        ORDER BY line_risk_score DESC, paid_amount DESC
        LIMIT 50
        """
    ).fetchdf()


@st.cache_data(show_spinner=False)
def load_risk_distribution():
    return con.execute(
        """
        SELECT
            CASE
                WHEN risk_score >= 70 THEN 'High'
                WHEN risk_score >= 40 THEN 'Medium'
                ELSE 'Low'
            END AS risk_level,
            COUNT(*) AS providers
        FROM provider_risk_scores
        GROUP BY risk_level
        ORDER BY providers DESC
        """
    ).fetchdf()


@st.cache_data(show_spinner=False)
def load_top_hcpcs():
    return con.execute(
        """
        SELECT
            hcpcs_code,
            COUNT(DISTINCT provider_npi) AS providers_flagged,
            AVG(
                utilization_points
                + payment_line_points
                + payment_patient_points
                + concentration_points
                + zscore_points
            ) AS avg_line_risk_score,
            SUM(paid_amount) AS paid_amount
        FROM provider_risk_findings
        WHERE
            utilization_points
            + payment_line_points
            + payment_patient_points
            + concentration_points
            + zscore_points > 0
        GROUP BY hcpcs_code
        ORDER BY avg_line_risk_score DESC, providers_flagged DESC
        LIMIT 20
        """
    ).fetchdf()


@st.cache_data(show_spinner=False)
def load_payment_distribution():
    return con.execute(
        """
        SELECT
            risk_score,
            analyzed_paid_amount,
            hcpcs_codes_flagged,
            total_risk_points
        FROM provider_risk_scores
        LIMIT 5000
        """
    ).fetchdf()


st.markdown(
    """
    <div class="hero-card">
        <div class="hero-title">🛡️ ClaimGuard AI</div>
        <div class="hero-subtitle">
            Fraud-risk triage dashboard for Medicaid provider billing patterns using HCPCS-level spending data.
        </div>
        <p class="small-note" style="color:#d1d5db; margin-top:10px;">
            This system identifies unusual billing behavior for audit prioritization. It does not determine fraud.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)


with st.sidebar:
    st.title("Control Panel")

    selected_risk = st.selectbox("Risk Level", ["All", "High", "Medium", "Low"])

    min_paid = st.number_input(
        "Minimum paid amount",
        min_value=0,
        value=0,
        step=1000,
        help="Filter providers by analyzed paid amount.",
    )

    top_n = st.slider("Number of providers", 10, 300, 75, step=5)

    st.divider()

    st.markdown("### Risk Score Meaning")
    st.markdown("🔴 **High:** 70–100")
    st.markdown("🟠 **Medium:** 40–69")
    st.markdown("🟢 **Low:** 0–39")

    st.divider()

    st.markdown("### Signals Used")
    st.caption(
        """
        - Claims per patient outlier  
        - Paid amount per claim line outlier  
        - Paid amount per patient outlier  
        - HCPCS payment concentration  
        - Peer-group z-score  
        """
    )


summary = load_summary()

k1, k2, k3, k4, k5 = st.columns(5)

k1.metric("Providers Flagged", f"{int(summary['providers_flagged'][0]):,}")
k2.metric("High-Risk Providers", f"{int(summary['high_risk_providers'][0]):,}")
k3.metric("Avg Risk Score", f"{summary['avg_risk_score'][0]:.1f}")
k4.metric("Max Risk Score", f"{summary['max_risk_score'][0]:.0f}")
k5.metric("Paid Reviewed", f"${summary['total_paid_reviewed'][0]:,.0f}")


providers_df = load_top_providers(
    selected_risk,
    min_paid,
    top_n,
)

if providers_df.empty:
    st.warning("No providers match the selected filters.")
    st.stop()

providers_df = providers_df.copy()
providers_df["risk_level"] = providers_df["risk_score"].apply(risk_label)
providers_df["risk_badge"] = providers_df["risk_score"].apply(risk_badge)


provider_labels = (
    "Provider NPI "
    + providers_df["provider_npi"].astype(str)
    + " | "
    + providers_df["risk_badge"].astype(str)
)

selected_label = st.sidebar.selectbox("Selected Provider", provider_labels.tolist())
selected_idx = provider_labels[provider_labels == selected_label].index[0]
selected_provider = providers_df.loc[selected_idx]
selected_npi = str(selected_provider["provider_npi"])
findings_df = load_provider_findings(selected_npi)


tab1, tab2, tab3, tab4 = st.tabs(
    [
        "📊 Overview",
        "🚨 Provider Risk Ranking",
        "🔎 Provider Deep Dive",
        "📝 Audit Brief",
    ]
)


with tab1:
    st.markdown("## System Overview")

    c1, c2 = st.columns([1, 1])

    with c1:
        risk_dist = load_risk_distribution()
        fig = px.pie(
            risk_dist,
            values="providers",
            names="risk_level",
            title="Provider Risk Distribution",
            hole=0.45,
        )
        fig.update_layout(height=420)
        st.plotly_chart(fig, use_container_width=True)

    with c2:
        payment_dist = load_payment_distribution()
        fig = px.scatter(
            payment_dist,
            x="analyzed_paid_amount",
            y="risk_score",
            size="hcpcs_codes_flagged",
            hover_data=["total_risk_points"],
            title="Risk Score vs Paid Amount Reviewed",
            labels={
                "analyzed_paid_amount": "Paid Amount Reviewed",
                "risk_score": "Risk Score",
            },
        )
        fig.update_layout(height=420)
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("## Highest-Risk HCPCS Codes")

    top_hcpcs = load_top_hcpcs()
    top_hcpcs["hcpcs_label"] = "HCPCS " + top_hcpcs["hcpcs_code"].astype(str)

    fig = px.bar(
        top_hcpcs.head(15),
        x="hcpcs_label",
        y="avg_line_risk_score",
        hover_data=["providers_flagged", "paid_amount"],
        title="HCPCS Codes With Highest Average Risk Findings",
        labels={
            "hcpcs_label": "HCPCS",
            "avg_line_risk_score": "Average Line Risk Score",
        },
    )
    fig.update_layout(xaxis_tickangle=-35, height=500)
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("How ClaimGuard AI scores risk"):
        st.markdown(
            """
            ClaimGuard AI compares providers against peers billing the same HCPCS code.

            The score is based on five signals:

            1. **High claims per patient** — detects unusual claim volume per patient.
            2. **High paid amount per claim line** — detects payment outliers for the same HCPCS code.
            3. **High paid amount per patient** — detects unusually high payment per patient.
            4. **HCPCS concentration** — detects providers whose payments are heavily concentrated in one code.
            5. **Peer-group z-score** — detects statistical outliers compared with similar billing lines.

            The tool does not conclude fraud. It prioritizes providers for human review.
            """
        )


with tab2:
    st.markdown("## High-Risk Provider Ranking")

    display_df = providers_df[
        [
            "risk_badge",
            "provider_npi",
            "billing_npi",
            "servicing_npi",
            "hcpcs_codes_flagged",
            "analyzed_paid_amount",
            "total_risk_points",
        ]
    ].rename(
        columns={
            "risk_badge": "Risk",
            "provider_npi": "Provider NPI",
            "billing_npi": "Billing NPI",
            "servicing_npi": "Servicing NPI",
            "hcpcs_codes_flagged": "Flagged HCPCS Codes",
            "analyzed_paid_amount": "Paid Amount Reviewed",
            "total_risk_points": "Total Risk Points",
        }
    )

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
    )

    csv = display_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download Provider Ranking CSV",
        data=csv,
        file_name="claimguard_provider_ranking.csv",
        mime="text/csv",
    )


with tab3:
    st.markdown("## Provider Deep Dive")

    st.markdown(
        f"""
        <div class="section-card">
            <h3>Provider NPI {selected_provider['provider_npi']}</h3>
            <p><b>Billing NPI:</b> {selected_provider['billing_npi']} &nbsp; | &nbsp;
            <b>Servicing NPI:</b> {selected_provider['servicing_npi']} &nbsp; | &nbsp;
            <b>Risk:</b> {selected_provider['risk_badge']}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    d1, d2, d3, d4 = st.columns(4)

    d1.metric("Risk Score", f"{selected_provider['risk_score']:.0f}/100")
    d2.metric("Flagged HCPCS Codes", f"{selected_provider['hcpcs_codes_flagged']}")
    d3.metric("Paid Amount Reviewed", f"${selected_provider['analyzed_paid_amount']:,.0f}")
    d4.metric("Total Risk Points", f"{selected_provider['total_risk_points']:,.0f}")

    if findings_df.empty:
        st.warning("No line-level findings found for this provider.")
    else:
        st.markdown("### Top Line-Level Findings")

        display_findings = findings_df[
            [
                "hcpcs_code",
                "patients",
                "claim_lines",
                "paid_amount",
                "months_observed",
                "claims_per_patient_ratio",
                "paid_per_claim_line_ratio",
                "paid_per_patient_ratio",
                "code_payment_share",
                "line_risk_score",
            ]
        ].rename(
            columns={
                "hcpcs_code": "HCPCS",
                "patients": "Patients",
                "claim_lines": "Claim Lines",
                "paid_amount": "Paid Amount",
                "months_observed": "Months Observed",
                "claims_per_patient_ratio": "Claims/Patient Ratio",
                "paid_per_claim_line_ratio": "Paid/Claim Line Ratio",
                "paid_per_patient_ratio": "Paid/Patient Ratio",
                "code_payment_share": "Payment Share",
                "line_risk_score": "Line Risk",
            }
        )

        st.dataframe(
            display_findings,
            use_container_width=True,
            hide_index=True,
        )

        chart_df = findings_df.head(12).copy()
        chart_df["hcpcs_label"] = "HCPCS " + chart_df["hcpcs_code"].astype(str)

        c1, c2 = st.columns([1, 1])

        with c1:
            fig = px.bar(
                chart_df,
                x="hcpcs_label",
                y="line_risk_score",
                title="Highest-Risk HCPCS Lines",
                labels={
                    "hcpcs_label": "HCPCS",
                    "line_risk_score": "Line Risk Score",
                },
            )
            fig.update_layout(xaxis_tickangle=-45, height=430)
            st.plotly_chart(fig, use_container_width=True)

        with c2:
            fig = px.scatter(
                chart_df,
                x="claims_per_patient_ratio",
                y="paid_per_claim_line_ratio",
                size="paid_amount",
                hover_name="hcpcs_label",
                title="Utilization Outlier vs Payment Outlier",
                labels={
                    "claims_per_patient_ratio": "Claims/Patient vs Peer",
                    "paid_per_claim_line_ratio": "Paid/Claim Line vs Peer",
                },
            )
            fig.update_layout(height=430)
            st.plotly_chart(fig, use_container_width=True)

        st.markdown("### Signal Breakdown for Top Finding")

        top_row = findings_df.iloc[0]

        signal_df = pd.DataFrame(
            {
                "Signal": [
                    "Utilization",
                    "Payment per Claim Line",
                    "Payment per Patient",
                    "Code Concentration",
                    "Z-Score Outlier",
                ],
                "Points": [
                    top_row["utilization_points"],
                    top_row["payment_line_points"],
                    top_row["payment_patient_points"],
                    top_row["concentration_points"],
                    top_row["zscore_points"],
                ],
            }
        )

        fig = px.bar(
            signal_df,
            x="Signal",
            y="Points",
            title="Risk Signal Contribution for Top Finding",
        )
        fig.update_layout(height=380)
        st.plotly_chart(fig, use_container_width=True)


with tab4:
    st.markdown("## Audit Triage Brief")

    memo = generate_rule_based_memo(selected_provider.to_dict(), findings_df)

    st.markdown(memo)

    st.download_button(
        label="Download Audit Brief",
        data=memo,
        file_name=f"claimguard_audit_brief_{selected_npi}.md",
        mime="text/markdown",
    )