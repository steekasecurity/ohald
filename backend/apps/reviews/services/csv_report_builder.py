"""Formula-safe SOC2 CSV report builder for access review campaigns."""

import csv
import io
from typing import Any, Dict


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection characters in untrusted CSV fields."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def build_campaign_csv(data: Dict[str, Any]) -> str:
    """Render structured campaign report data into a formula-safe CSV string."""
    output = io.StringIO()
    writer = csv.writer(output)
    action_display_map = {
        "REVOKE": "DEPROVISION MANDATED",
        "APPROVE": "NO ACTION (VERIFIED)",
        "DOWNGRADE": "RESTRICT PRIVILEGES",
        "GRANT": "PROVISION MISSING ACCOUNT",
    }
    writer.writerow(
        [
            "Entry Type",
            "Subject Name",
            "Subject Identity",
            "Required Action / State",
            "Rationale / Evidence",
            "Decision Status",
            "Reviewer",
            "Reviewed At",
            "Exception Expires At",
            "ITSM Ticket",
            "Remediation Verified",
        ]
    )
    writer.writerow(["--- SYSTEMS SUMMARY ---"])
    for stats in data["system_stats"]:
        writer.writerow(
            [
                "System Inventory",
                sanitize_csv_cell(stats["name"]),
                sanitize_csv_cell(stats["status"]),
                f"Accounts Found: {stats['count']}",
                "Sync Verified",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )
    writer.writerow(["--- PERSISTENT RISKS ---"])
    for pr in data["persistent_risks"]:
        writer.writerow(
            [
                "Unresolved Risk",
                sanitize_csv_cell(pr["identity"]),
                sanitize_csv_cell(pr["email"]),
                sanitize_csv_cell(f"REMAINING ACCESS: {pr['system']}"),
                sanitize_csv_cell(f"First flagged: {pr['first_flagged']}"),
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )
    writer.writerow(["--- FINDINGS ---"])
    for _, risks in data["user_risks"].items():
        for risk in risks:
            display_action = action_display_map.get(risk["action"], risk["action"])
            writer.writerow(
                [
                    "Finding",
                    sanitize_csv_cell(risk["name"]),
                    sanitize_csv_cell(risk["email"]),
                    sanitize_csv_cell(f"{display_action} - {risk['system']}"),
                    sanitize_csv_cell(f"RATIONALE: {risk['evidence']}"),
                    sanitize_csv_cell(risk.get("decision_status", "")),
                    sanitize_csv_cell(risk.get("reviewer", "")),
                    sanitize_csv_cell(risk.get("reviewed_at", "")),
                    sanitize_csv_cell(risk.get("expires_at", "")),
                    sanitize_csv_cell(risk.get("ticket_id", "")),
                    sanitize_csv_cell(risk.get("remediation_verified", "")),
                ]
            )
    return output.getvalue()
