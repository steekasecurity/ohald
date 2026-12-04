"""Campaign compliance reporting service (JSON data, CSV export, PDF & ZIP evidence pack)."""

from collections import defaultdict
import io
from typing import Any, Dict
import zipfile

from apps.reviews.models import Campaign, Recommendation
from apps.systems.models import SystemSyncRequest

from .csv_report_builder import build_campaign_csv, sanitize_csv_cell as _sanitize_csv_cell
from .pdf_report_builder import build_campaign_pdf


def _rec_identity(rec: Recommendation) -> tuple[str, str]:
    """Return `(display_name, email)` safely for both matched and orphan recommendations."""
    if rec.user:
        return rec.user.name or rec.user.email, rec.user.email
    evidence = rec.matching_evidence or {}
    email = rec.user_email or evidence.get("email") or rec.user_id_external or "unknown"
    name = evidence.get("name") or f"[Orphan] {email}"
    return name, email


class ReportService:
    """Service for generating SOC2 access review reports and evidence packs."""

    def get_campaign_report_data(self, campaign_id: int) -> Dict[str, Any]:
        """Gather structured metrics, risks, persistence, and delinquency for a campaign."""
        try:
            current_campaign = Campaign.objects.get(id=campaign_id)
            previous_campaign = (
                Campaign.objects.filter(organization_id=current_campaign.organization_id)
                .exclude(id=current_campaign.id)
                .order_by("-id")
                .first()
            )
        except Campaign.DoesNotExist as exc:
            raise ValueError(f"Campaign {campaign_id} not found.") from exc

        current_recs = Recommendation.objects.filter(campaign=current_campaign).select_related(
            "reviewer", "user"
        )

        system_stats = []
        total_identities = 0
        for system in current_campaign.target_systems.all():
            sys_count = current_recs.filter(matching_evidence__system_name=system.name).count()
            if sys_count > 0:
                sys_status = "VERIFIED"
            elif system.connector_type == "DISCONNECTED":
                has_completed_sync = SystemSyncRequest.objects.filter(
                    system=system, status=SystemSyncRequest.Status.COMPLETED
                ).exists()
                sys_status = "VERIFIED" if has_completed_sync else "PENDING_EVIDENCE"
            else:
                sys_status = "DATA_MISSING"
            system_stats.append({"name": system.name, "count": sys_count, "status": sys_status})
            total_identities += sys_count

        user_risks = defaultdict(list)
        for rec in current_recs:
            evidence = rec.matching_evidence or {}
            subj_name, subj_email = _rec_identity(rec)
            user_risks[subj_email].append(
                {
                    "name": subj_name,
                    "email": subj_email,
                    "system": evidence.get("system_name", "Unknown"),
                    "role": rec.access_level,
                    "is_privileged": rec.is_privileged,
                    "action": rec.ai_action,
                    "decision_status": rec.status,
                    "evidence": rec.ai_citation,
                    "reviewer": rec.reviewer.email if rec.reviewer else "UNASSIGNED",
                    "reviewed_at": rec.reviewed_at.isoformat() if rec.reviewed_at else "",
                    "expires_at": rec.expires_at.isoformat() if rec.expires_at else "",
                    "ticket_id": rec.remediation_ticket_id or "",
                    "remediation_verified": bool(rec.remediation_verified),
                }
            )

        open_revoke_recs = current_recs.filter(ai_action="REVOKE").exclude(
            status__in=["APPROVED_MANUAL", "REJECTED", "DEPROVISIONED"]
        )

        persistent_risks = []
        if previous_campaign:
            prev_revokes = {
                _rec_identity(r)[1].lower()
                for r in Recommendation.objects.filter(
                    campaign=previous_campaign, ai_action="REVOKE"
                )
                .exclude(status__in=["APPROVED_MANUAL", "REJECTED", "DEPROVISIONED"])
                .select_related("user")
            }
            for rec in open_revoke_recs:
                evidence = rec.matching_evidence or {}
                subj_name, subj_email = _rec_identity(rec)
                if subj_email.lower() in prev_revokes:
                    persistent_risks.append(
                        {
                            "identity": subj_name,
                            "email": subj_email,
                            "system": evidence.get("system_name", "Unknown"),
                            "first_flagged": previous_campaign.created_at,
                        }
                    )

        delinquent_reviewers = []
        rev_data = (
            current_recs.filter(status="PENDING")
            .values("reviewer__name", "reviewer__email")
            .distinct()
        )
        for rev in rev_data:
            p_count = current_recs.filter(
                reviewer__email=rev["reviewer__email"], status="PENDING"
            ).count()
            delinquent_reviewers.append(
                {
                    "name": rev["reviewer__name"] or "Unassigned",
                    "email": rev["reviewer__email"],
                    "count": p_count,
                }
            )

        system_revocations = defaultdict(list)
        for rec in open_revoke_recs:
            evidence = rec.matching_evidence or {}
            subj_name, subj_email = _rec_identity(rec)
            system_revocations[evidence.get("system_name", "Unknown")].append(
                {
                    "identity": subj_name,
                    "email": subj_email,
                    "role": rec.access_level,
                    "rationale": rec.ai_citation,
                }
            )

        pending_syncs = [
            {"system": s.system.name, "requested_at": s.created_at}
            for s in SystemSyncRequest.objects.filter(
                organization_id=current_campaign.organization_id, status="PENDING"
            )
        ]

        return {
            "campaign": {
                "id": current_campaign.id,
                "name": current_campaign.name,
                "created_at": current_campaign.created_at,
                "status": current_campaign.status,
                "review_scope": current_campaign.review_scope,
                "certification_entry_hash": (current_campaign.metrics or {}).get(
                    "certification_entry_hash"
                ),
            },
            "system_stats": system_stats,
            "total_identities": total_identities,
            "user_risks": dict(user_risks),
            "system_revocations": dict(system_revocations),
            "persistent_risks": persistent_risks,
            "delinquent_reviewers": delinquent_reviewers,
            "pending_syncs": pending_syncs,
            "low_risk_count": current_recs.filter(ai_action="APPROVE").count(),
        }

    def generate_csv_report(self, campaign_id: int) -> str:
        """Generate a formula-safe CSV string of the campaign report."""
        return build_campaign_csv(self.get_campaign_report_data(campaign_id))

    def generate_pdf_report(self, campaign_id: int) -> bytes:
        """Generate a cryptographic PDF Certification of Review."""
        return build_campaign_pdf(self.get_campaign_report_data(campaign_id))

    def generate_audit_evidence_pack(self, campaign_id: int) -> bytes:
        """Generate a ZIP archive containing both the PDF certification and CSV raw findings."""
        pdf_content = self.generate_pdf_report(campaign_id)
        csv_content = self.generate_csv_report(campaign_id)
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w") as zf:
            zf.writestr(f"Audit_Report_Campaign_{campaign_id}.pdf", pdf_content)
            zf.writestr(f"Raw_Findings_Campaign_{campaign_id}.csv", csv_content)
        return zip_buffer.getvalue()


__all__ = ["ReportService", "_sanitize_csv_cell"]
