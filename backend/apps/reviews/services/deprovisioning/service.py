"""Polymorphic Deprovisioning Engine routing across all connectors via ConnectorFactory."""

import logging

from django.db import transaction
from django.utils import timezone

from apps.reviews.models import PendingDeprovisioning, Recommendation
from apps.systems.models import System, SystemUser
from apps.systems.services.connector_factory import ConnectorFactory

logger = logging.getLogger(__name__)


class DeprovisioningService:
    """Orchestrates gated, blast-radius-protected access removal across all enterprise systems."""

    REVOCATION_THRESHOLD_PERCENT = 10.0

    @transaction.atomic
    def queue_deprovisioning(self, recommendation_id: int) -> PendingDeprovisioning:
        """Create a PendingDeprovisioning gate record and check the 10% blast-radius guardrail."""
        rec = Recommendation.objects.get(id=recommendation_id)
        if rec.ai_action not in ("REVOKE", "DOWNGRADE"):
            raise ValueError("Only 'REVOKE' or 'DOWNGRADE' findings can be queued for remediation.")

        rec.status = "PENDING_DEPROVISIONING"
        rec.save()

        is_locked = self._check_safety_threshold(rec.organization_id)
        pending, _ = PendingDeprovisioning.objects.update_or_create(
            recommendation=rec,
            defaults={
                "status": (
                    PendingDeprovisioning.Status.PENDING
                    if not is_locked
                    else PendingDeprovisioning.Status.LOCKED_BY_GUARDRAIL
                ),
                "organization_id": rec.organization_id,
            },
        )
        if is_locked:
            logger.warning(
                "GUARDRAIL TRIGGERED: Bulk deprovisioning locked for Org %s.", rec.organization_id
            )
        return pending

    def _check_safety_threshold(self, org_id) -> bool:
        from apps.users.models import User

        active_users = User.objects.filter(organization_id=org_id, is_active=True).count()
        hris_users = SystemUser.all_objects.filter(
            organization_id=org_id, system__is_system_of_truth=True, status__iexact="active"
        ).count()
        denominator = max(active_users, hris_users)
        if denominator == 0:
            return False
        pending_count = PendingDeprovisioning.objects.filter(
            organization_id=org_id,
            status__in=["PENDING", "APPROVED"],
        ).count()
        return ((pending_count / denominator) * 100.0) >= self.REVOCATION_THRESHOLD_PERCENT

    @transaction.atomic
    def reconcile_revocation(self, pending_id: int) -> None:
        """Re-sync target system and verify that revoked identity/access was removed."""
        pending = PendingDeprovisioning.objects.get(id=pending_id)
        if pending.status != "EXECUTED":
            return

        rec = pending.recommendation
        if rec.system_id:
            system = rec.system
        else:
            system_name = (rec.matching_evidence or {}).get("system_name")
            system = System.objects.get(name=system_name, organization_id=rec.organization_id)

        from apps.systems.services.sync_service import SyncService

        SyncService().sync_system(system.id)
        subject_email = (
            rec.user.email
            if rec.user
            else (rec.user_email or (rec.matching_evidence or {}).get("email") or rec.user_id_external)
        )
        still_exists = (
            SystemUser.objects.filter(system=system, email__iexact=subject_email)
            .exclude(status__in=["suspended", "disabled", "inactive", "terminated"])
            .exists()
            if subject_email and rec.ai_action == "REVOKE"
            else False
        )

        if still_exists:
            pending.status = PendingDeprovisioning.Status.REMEDIATION_FAILED
            pending.save()
            from apps.reviews.services.remediation.orchestrator import RemediationOrchestrator

            RemediationOrchestrator().escalate_failure(
                rec, "Reconciliation Failure: User still active in system after revocation."
            )

    @transaction.atomic
    def approve_execution(self, pending_id: int, analyst) -> PendingDeprovisioning:
        """Analyst approves staged revocation for technical execution."""
        pending = PendingDeprovisioning.objects.get(id=pending_id)
        pending.status = PendingDeprovisioning.Status.APPROVED
        pending.approved_by = analyst
        pending.approved_at = timezone.now()
        pending.save()
        return pending

    @transaction.atomic
    def execute_revocation(self, pending_id: int) -> bool:
        """Execute APPROVED revocation/downgrade polymorphically through ConnectorFactory."""
        pending = PendingDeprovisioning.objects.select_related("recommendation__user").get(
            id=pending_id
        )
        if pending.status != PendingDeprovisioning.Status.APPROVED:
            raise PermissionError(
                "Execution denied: Request has not been approved by a Security Analyst."
            )

        rec = pending.recommendation
        prior_unlocked_by = (pending.execution_log or {}).get("guardrail_unlocked_by")
        evidence = rec.matching_evidence or {}

        if rec.system_id:
            system = rec.system
        else:
            system_name = evidence.get("system_name")
            try:
                system = System.objects.get(name=system_name, organization_id=rec.organization_id)
            except System.DoesNotExist:
                pending.status = PendingDeprovisioning.Status.FAILED
                pending.execution_log = {"error": f"System '{system_name}' not found."}
                pending.save()
                return False

        try:
            connector = ConnectorFactory.get_connector(system)
        except NotImplementedError as exc:
            pending.status = PendingDeprovisioning.Status.FAILED
            pending.execution_log = {"error": str(exc)}
            pending.save()
            return False

        external_id = (
            rec.user_id_external
            or (rec.user.email if rec.user else None)
            or rec.user_email
            or evidence.get("email")
        )
        if rec.ai_action == "DOWNGRADE":
            role_or_group = evidence.get("revoke_scope") or rec.access_level
        else:
            role_or_group = evidence.get("revoke_scope") or "__ACCOUNT__"

        result = dict(connector.revoke_access(external_id, role_or_group, dry_run=False) or {})
        if prior_unlocked_by:
            result["guardrail_unlocked_by"] = prior_unlocked_by
        pending.execution_log = result

        if result.get("status") == "success":
            pending.status = PendingDeprovisioning.Status.EXECUTED
            pending.save()
            rec.status = "DEPROVISIONED"
            rec.remediation_verified = True
            rec.remediated_at = timezone.now()
            rec.save()
            return True

        pending.status = PendingDeprovisioning.Status.FAILED
        pending.save()
        try:
            from apps.reviews.services.remediation.orchestrator import RemediationOrchestrator

            RemediationOrchestrator().escalate_failure(
                rec, result.get("error", "Automated revocation failed or requires manual ITSM action")
            )
        except Exception as exc:
            logger.error("Failed to trigger automated escalation: %s", exc)
        return False
