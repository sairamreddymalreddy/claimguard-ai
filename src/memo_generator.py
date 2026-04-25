def generate_rule_based_memo(provider_row, findings_df) -> str:
    provider_npi = provider_row.get("provider_npi", "Unknown Provider")
    billing_npi = provider_row.get("billing_npi", "N/A")
    servicing_npi = provider_row.get("servicing_npi", "N/A")
    risk_score = provider_row.get("risk_score", 0)

    top = findings_df.head(5)

    lines = []
    lines.append("# ClaimGuard AI Audit Triage Brief")
    lines.append("")
    lines.append(f"**Provider NPI:** {provider_npi}")
    lines.append(f"**Billing NPI:** {billing_npi}")
    lines.append(f"**Servicing NPI:** {servicing_npi}")
    lines.append(f"**Risk Score:** {risk_score}/100")
    lines.append("")
    lines.append("## Summary")
    lines.append(
        "This provider was flagged by ClaimGuard AI for unusual Medicaid billing patterns "
        "relative to other providers billing the same HCPCS codes. "
        "These findings do not establish fraud, but they indicate that the provider may "
        "warrant prioritization for audit review, documentation sampling, or medical necessity validation."
    )
    lines.append("")
    lines.append("## Key Risk Findings")

    if findings_df.empty:
        lines.append("- No line-level findings were available for this provider.")
    else:
        for _, row in top.iterrows():
            hcpcs = row.get("hcpcs_code", "")
            util_ratio = row.get("claims_per_patient_ratio", 0) or 0
            pay_line_ratio = row.get("paid_per_claim_line_ratio", 0) or 0
            pay_patient_ratio = row.get("paid_per_patient_ratio", 0) or 0
            share = row.get("code_payment_share", 0) or 0
            line_score = row.get("line_risk_score", 0) or 0

            lines.append(
                f"- **HCPCS {hcpcs}:** "
                f"line risk score {line_score:.0f}. "
                f"Claims per patient ratio: {util_ratio:.2f}x; "
                f"paid per claim line ratio: {pay_line_ratio:.2f}x; "
                f"paid per patient ratio: {pay_patient_ratio:.2f}x; "
                f"payment concentration: {share:.1%}."
            )

    lines.append("")
    lines.append("## Recommended Next Steps")
    lines.append("- Review documentation for the highest-risk HCPCS codes.")
    lines.append("- Validate medical necessity for high-utilization services.")
    lines.append("- Compare billing behavior against other providers billing the same HCPCS codes.")
    lines.append("- Sample claims from months with the highest paid amounts.")
    lines.append("- Check whether coding patterns changed suddenly over time.")
    lines.append("")
    lines.append("## Disclaimer")
    lines.append(
        "This report is a risk triage output only. It does not determine fraud, waste, or abuse. "
        "Any enforcement, audit, or compliance action should be based on additional investigation and official review."
    )

    return "\n".join(lines)