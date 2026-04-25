# ClaimGuard AI

**ClaimGuard AI** is a fraud-risk triage dashboard for Medicaid provider billing patterns. It uses **DuckDB**, **Streamlit**, and **HCPCS-level anomaly scoring** to help program integrity teams identify providers that may warrant human review.

> **Important:** ClaimGuard AI does **not** determine fraud. It identifies unusual billing behavior for audit prioritization.

---

## Project Overview

Government healthcare programs process large volumes of provider billing data. Manual review makes it difficult to quickly identify which providers should be prioritized for deeper audit, documentation review, or medical necessity validation.

ClaimGuard AI analyzes Medicaid Provider Spending data and compares each provider's billing behavior against peers billing the same **HCPCS code**.

The system flags unusual billing patterns such as:

- High claims per patient
- High paid amount per claim line
- High paid amount per patient
- Heavy payment concentration in one HCPCS code
- Statistical outliers compared with peer providers

---

## Demo Pitch

ClaimGuard AI helps CMS and HHS program integrity teams prioritize Medicaid providers for audit review.

It compares providers against peers billing the same HCPCS code, calculates anomaly signals, assigns a risk score, and generates an audit-ready triage brief.

The goal is not to accuse providers of fraud, but to help investigators focus on the most unusual billing patterns first.

---

## Dataset

This project uses the **HHS Medicaid Provider Spending** dataset.

The local DuckDB dataset file is not included in this repository because it is large.

To run locally, download the DuckDB version of the dataset and place it here:

```text
data/raw/medicaid_provider_spending.duckdb
```

Expected source table:

```text
dataset
```

Expected columns:

```text
BILLING_PROVIDER_NPI_NUM
SERVICING_PROVIDER_NPI_NUM
HCPCS_CODE
CLAIM_FROM_MONTH
TOTAL_PATIENTS
TOTAL_CLAIM_LINES
TOTAL_PAID
```

---

## Core Data Fields

| Field | Meaning |
|---|---|
| `BILLING_PROVIDER_NPI_NUM` | NPI of the billing provider |
| `SERVICING_PROVIDER_NPI_NUM` | NPI of the servicing provider |
| `HCPCS_CODE` | Healthcare procedure/service code |
| `CLAIM_FROM_MONTH` | Claim month |
| `TOTAL_PATIENTS` | Number of patients associated with the provider-code-month record |
| `TOTAL_CLAIM_LINES` | Number of claim lines billed |
| `TOTAL_PAID` | Total Medicaid paid amount |

When billing NPI is missing, the system falls back to servicing NPI:

$$
\text{provider\_npi} = \operatorname{COALESCE}(\text{billing\_npi}, \text{servicing\_npi})
$$

---

## Risk Signal Methodology

ClaimGuard AI calculates provider-level risk using multiple signals. Each signal captures a different type of unusual billing behavior.

---

### 1. Claims Per Patient Outlier

This signal measures whether a provider bills unusually many claim lines per patient for a given HCPCS code.

$$
\text{claims\_per\_patient} =
\frac{\text{total\_claim\_lines}}{\text{total\_patients}}
$$

A high value may indicate unusually frequent billing activity per patient.

Example interpretation:

> If most providers bill 2 claim lines per patient for a code, but one provider bills 20 claim lines per patient, that provider should be prioritized for review.

---

### 2. Paid Amount Per Claim Line Outlier

This signal measures whether a provider receives unusually high payment per claim line compared with other providers billing the same HCPCS code.

$$
\text{paid\_per\_claim\_line} =
\frac{\text{total\_paid}}{\text{total\_claim\_lines}}
$$

A high value may indicate that the provider is receiving unusually large payments per claim line.

---

### 3. Paid Amount Per Patient Outlier

This signal measures whether a provider receives unusually high total payment per patient.

$$
\text{paid\_per\_patient} =
\frac{\text{total\_paid}}{\text{total\_patients}}
$$

A high value may indicate that a provider is generating unusually expensive billing patterns per patient.

---

### 4. HCPCS Payment Concentration

This signal measures whether a provider's total Medicaid payment is heavily concentrated in one HCPCS code.

$$
\text{code\_payment\_share} =
\frac{\text{paid\_amount\_for\_hcpcs}}{\text{total\_provider\_paid\_amount}}
$$

A high concentration can be useful for audit triage because it shows that one billing code dominates the provider's payment profile.

Example:

$$
\text{code\_payment\_share} = 0.85
$$

This means 85% of the provider's analyzed payment comes from one HCPCS code.

---

### 5. Peer-Group Ratio

ClaimGuard AI compares each provider-HCPCS line against other providers billing the same HCPCS code.

For example, the claims-per-patient ratio is:

$$
\text{claims\_per\_patient\_ratio} =
\frac{\text{provider claims per patient}}{\text{peer median claims per patient}}
$$

Similarly:

$$
\text{paid\_per\_claim\_line\_ratio} =
\frac{\text{provider paid per claim line}}{\text{peer median paid per claim line}}
$$

$$
\text{paid\_per\_patient\_ratio} =
\frac{\text{provider paid per patient}}{\text{peer median paid per patient}}
$$

A ratio of 1.0 means the provider is close to the peer median.

A ratio of 3.0 means the provider is 3 times higher than the peer median.

---

### 6. Peer-Group Z-Score

The z-score measures how far a provider is from the peer-group average.

$$
z =
\frac{x - \mu}{\sigma}
$$

Where:

| Symbol | Meaning |
|---|---|
| $x$ | Provider's value |
| $\mu$ | Peer-group mean |
| $\sigma$ | Peer-group standard deviation |

Higher z-scores indicate stronger statistical outliers.

General interpretation:

| Z-Score | Meaning |
|---:|---|
| 0 to 1 | Normal |
| 1 to 2 | Slightly unusual |
| 2 to 3 | Suspicious |
| 3+ | Strong outlier |

---

## Risk Scoring Logic

Each provider-HCPCS line receives points based on anomaly severity.

### Utilization Points

Based on claims-per-patient ratio:

| Condition | Points |
|---|---:|
| Ratio $\geq 5$ | 25 |
| Ratio $\geq 3$ | 18 |
| Ratio $\geq 2$ | 10 |
| Otherwise | 0 |

---

### Payment Per Claim Line Points

Based on paid-per-claim-line ratio:

| Condition | Points |
|---|---:|
| Ratio $\geq 4$ | 25 |
| Ratio $\geq 2.5$ | 18 |
| Ratio $\geq 1.75$ | 10 |
| Otherwise | 0 |

---

### Payment Per Patient Points

Based on paid-per-patient ratio:

| Condition | Points |
|---|---:|
| Ratio $\geq 4$ | 20 |
| Ratio $\geq 2.5$ | 14 |
| Ratio $\geq 1.75$ | 8 |
| Otherwise | 0 |

---

### Concentration Points

Based on HCPCS payment concentration:

| Condition | Points |
|---|---:|
| Share $\geq 0.85$ | 15 |
| Share $\geq 0.70$ | 10 |
| Share $\geq 0.50$ | 5 |
| Otherwise | 0 |

---

### Z-Score Points

Based on the maximum z-score across utilization and payment metrics:

| Condition | Points |
|---|---:|
| Any z-score $\geq 4$ | 15 |
| Any z-score $\geq 3$ | 10 |
| Any z-score $\geq 2$ | 5 |
| Otherwise | 0 |

---

## Provider-HCPCS Line Risk Score

Each provider-HCPCS line receives a risk score:

$$
\text{line\_risk\_score} =
P_u + P_l + P_p + P_c + P_z
$$

Where:

| Term | Meaning |
|---|---|
| $P_u$ | Utilization points |
| $P_l$ | Payment per claim line points |
| $P_p$ | Payment per patient points |
| $P_c$ | Concentration points |
| $P_z$ | Z-score points |

---

## Provider-Level Risk Score

The final provider risk score is based on the provider's highest-risk HCPCS line plus a small adjustment for the number of flagged HCPCS codes.

$$
\text{provider\_risk\_score} =
\min\left(100,\ \text{max\_line\_risk\_score} + \min(20,\ 2 \times \text{flagged\_hcpcs\_count})\right)
$$

Risk levels:

| Score | Risk Level |
|---:|---|
| 0-39 | Low |
| 40-69 | Medium |
| 70-100 | High |

---

## Why This Is Not Just a Chatbot

ClaimGuard AI does not rely on a generic chatbot interface.

Instead, it combines:

1. Structured Medicaid spending data
2. DuckDB-based large-scale querying
3. Peer-group anomaly detection
4. Provider-level risk scoring
5. Interactive Streamlit dashboard
6. Downloadable audit triage brief

The AI-style brief is generated after the statistical analysis. The core product is the risk triage engine.

---

## Tech Stack

| Tool | Purpose |
|---|---|
| Python | Core programming language |
| DuckDB | Local analytical database for large healthcare data |
| Streamlit | Interactive dashboard |
| Pandas | Data manipulation for dashboard outputs |
| Plotly | Interactive visualizations |
| PyArrow | Parquet support |

---

## Repository Structure

```text
claimguard-ai/
│
├── app/
│   └── streamlit_app.py
│
├── src/
│   ├── config.py
│   ├── inspect_duckdb.py
│   ├── prepare_tables.py
│   ├── risk_engine.py
│   └── memo_generator.py
│
├── data/
│   ├── raw/
│   │   └── .gitkeep
│   ├── processed/
│   │   └── .gitkeep
│   └── .gitkeep
│
├── outputs/
│   └── .gitkeep
│
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Setup

Create and activate a virtual environment.

### Git Bash / macOS / Linux

```bash
python -m venv .venv
source .venv/Scripts/activate
```

### Windows PowerShell

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

---

## Data Setup

Download the DuckDB version of the HHS Medicaid Provider Spending dataset and place it at:

```text
data/raw/medicaid_provider_spending.duckdb
```

The dataset file is intentionally excluded from GitHub using `.gitignore`.

---

## Run the Project

First inspect the DuckDB file:

```bash
python src/inspect_duckdb.py
```

Prepare the normalized app database:

```bash
python src/prepare_tables.py
```

Run the risk engine:

```bash
python src/risk_engine.py
```

Start the Streamlit dashboard:

```bash
streamlit run app/streamlit_app.py
```

---

## Demo Mode

For faster local development and hackathon demos, `src/config.py` includes demo settings:

```python
DEMO_MODE = True
DEMO_START_MONTH = "2023-01"
DEMO_ROW_LIMIT = 1_000_000
```

This limits processing to a recent sample of the dataset.

To process the full dataset, change:

```python
DEMO_MODE = False
```

Then rerun:

```bash
python src/prepare_tables.py
python src/risk_engine.py
streamlit run app/streamlit_app.py
```

---

## Dashboard Features

The Streamlit dashboard includes:

- Executive KPI cards
- Risk score distribution
- Risk score vs paid amount visualization
- Highest-risk HCPCS codes
- Provider risk ranking
- Provider deep dive
- HCPCS-level risk findings
- Signal breakdown chart
- Downloadable audit triage brief

---

## Audit Triage Brief

ClaimGuard AI generates a rule-based audit triage brief for a selected provider.

The brief includes:

- Provider NPI
- Billing NPI
- Servicing NPI
- Risk score
- Key HCPCS-level findings
- Recommended next steps
- Disclaimer that the result is not a fraud determination

---

## Important Disclaimer

ClaimGuard AI is a risk triage prototype.

It does not determine fraud, waste, abuse, legal liability, or provider misconduct.

Any audit, enforcement, or compliance action should be based on additional investigation, documentation review, and official human judgment.

---

## Security and Privacy

This repository does not include:

- API keys
- Credentials
- `.env` files
- Raw DuckDB dataset files
- Generated local databases
- Processed Parquet files

The following are excluded through `.gitignore`:

```text
.venv/
.env
data/raw/*
data/processed/*
data/*.duckdb
outputs/*
.streamlit/secrets.toml
```

---

## Hackathon Context

ClaimGuard AI was built for an AI for Government hackathon focused on creating AI-native products for government and government-adjacent workflows.

The project targets the fraud-risk triage and program integrity workflow by combining structured public healthcare spending data, anomaly detection, and audit-ready summarization.

---

## Future Improvements

Potential next steps include:

- Add provider metadata from NPI registry
- Add HCPCS descriptions
- Add state-level filtering if location metadata is available
- Add month-over-month spike detection
- Add provider network relationship graph
- Add LLM-generated investigation summaries
- Add exportable PDF reports
- Deploy the dashboard to Streamlit Community Cloud or another hosting platform

---

## License

This project is a hackathon prototype. Add a license if you plan to maintain or distribute it further.
