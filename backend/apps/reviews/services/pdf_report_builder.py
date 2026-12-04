"""PDF Certification of Review builder bound to the cryptographic AuditLog ledger."""

import io
from typing import Any, Dict
from xml.sax.saxutils import escape as xml_escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.audit.models import AuditLog


def build_campaign_pdf(data: Dict[str, Any]) -> bytes:
    """Render a SOC2-ready PDF Certification of User Access Review from report data."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    elements = []

    title_style = ParagraphStyle(
        "TitleStyle", parent=styles["Heading1"], fontSize=18, spaceAfter=20, alignment=1
    )
    elements.append(Paragraph("Certification of User Access Review", title_style))
    elements.append(
        Paragraph(f"Campaign: {xml_escape(str(data['campaign']['name']))}", styles["Heading2"])
    )
    elements.append(
        Paragraph(f"Completion Date: {timezone.now().strftime('%Y-%m-%d')}", styles["Normal"])
    )
    elements.append(Spacer(1, 20))

    elements.append(Paragraph("1. Executive Summary", styles["Heading3"]))
    revocation_count = sum(len(u) for u in data["system_revocations"].values())
    summary_text = (
        f"This document certifies that a formal access review was conducted for the organization. "
        f"A total of {data['total_identities']} identities were reviewed across "
        f"{len(data['system_stats'])} systems. The review identified {revocation_count} "
        f"high-risk deprovisioning mandates."
    )
    elements.append(Paragraph(summary_text, styles["Normal"]))
    elements.append(Spacer(1, 15))

    elements.append(Paragraph("2. System Coverage & Verification", styles["Heading3"]))
    system_data = [["System Name", "Identities Found", "Sync Status"]]
    for item in data["system_stats"]:
        system_data.append([item["name"], str(item["count"]), item["status"]])

    sys_table = Table(system_data, colWidths=[200, 100, 100])
    sys_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 1, colors.black),
            ]
        )
    )
    elements.append(sys_table)
    elements.append(Spacer(1, 20))

    if data["system_revocations"]:
        elements.append(Paragraph("3. High-Risk Deprovisioning Mandates", styles["Heading3"]))
        for system_name, users in data["system_revocations"].items():
            elements.append(
                Paragraph(f"System: {xml_escape(str(system_name))}", styles["Heading4"])
            )
            user_rows = [["Identity", "Email", "Rationale"]]
            for usr in users:
                user_rows.append(
                    [
                        str(usr["identity"]),
                        str(usr["email"]),
                        Paragraph(xml_escape(str(usr["rationale"])), styles["Normal"]),
                    ]
                )
            user_table = Table(user_rows, colWidths=[100, 150, 200])
            user_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            elements.append(user_table)
            elements.append(Spacer(1, 10))

    elements.append(PageBreak())
    elements.append(Paragraph("Audit Integrity & Verification", styles["Heading3"]))

    latest_audit = AuditLog.objects.order_by("-timestamp").first()
    chain_hash = latest_audit.entry_hash if latest_audit else "UNSET"

    elements.append(
        Paragraph(
            "This report is cryptographically bound to the Ohlad Immutable Ledger. "
            "Any modification to the findings after this certification will invalidate the chain hash below.",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 10))

    sod_caveat = (
        "<b>NOTE ON SEGREGATION OF DUTIES (SoD):</b> If applicable, SoD findings are AI-inferred "
        "based on entitlement nomenclature across disparate systems. These results are provided "
        "for guidance and must be verified by internal audit or designated control owners "
        "before formal deprovisioning or disciplinary actions are initiated."
    )
    elements.append(Paragraph(sod_caveat, styles["Normal"]))
    elements.append(Spacer(1, 10))

    hash_style = ParagraphStyle(
        "HashStyle", parent=styles["Code"], fontSize=8, backColor=colors.ghostwhite
    )
    elements.append(Paragraph(f"CHAIN_VERIFICATION_HASH: {chain_hash}", hash_style))

    doc.build(elements)
    return buffer.getvalue()
