"""Closed-loop ITSM (Atlassian Jira / ServiceNow) ticket remediation tracker ('Trust, then Verify')."""

import logging
from typing import Any, Dict, Optional, Set

from django.contrib.contenttypes.models import ContentType
from django.db import models, transaction
from django.utils import timezone

from apps.audit.models import AuditLog, DriftAlert
from apps.core.context import (
    clear_current_organization_id,
    get_current_organization_id,
    set_current_organization_id,
)
from apps.reviews.models import LifecycleAction, Recommendation
from apps.systems.models import System, SystemUser
from apps.systems.services.sync_service import SyncService
from .orchestrator import resolve_tenant_itsm_provider

logger = logging.getLogger(__name__)

_COMPLETED_STATUSES = {"done", "resolved", "closed", "complete", "completed"}
_INACTIVE_USER_STATES = {"inactive", "suspended", "terminated", "deprovisioned", "disabled"}
_SKIP_TICKETS = {"", "JIRA-UNCONFIGURED", "ITSM-UNCONFIGURED", "JIRA-UNKNOWN"}


class TicketRemediationTracker:
    """Polls or receives ITSM ticket completions, syncs target systems, and verifies remediation."""

    def _sync_once(self, system: Optional[System], synced_ids: Set[int]) -> None:
        if (
            system is None
            or system.id in synced_ids
            or system.connector_type == System.ConnectorType.DISCONNECTED
        ):
            return
        synced_ids.add(system.id)
        try:
            SyncService().sync_system(system.id)
        except Exception as exc:
            logger.warning("Post-ticket verification sync failed for %s: %s", system.name, exc)

    @staticmethod
    def _has_active_account(system: Optional[System], email: str, ext_id: str) -> bool:
        if system is None or system.connector_type == System.ConnectorType.DISCONNECTED:
            return False
        qs = SystemUser.all_objects.filter(system=system)
        q = models.Q()
        if email:
            q |= models.Q(email__iexact=email)
        if ext_id:
            q |= models.Q(user_id=ext_id)
        if not q:
            return False
        for su in qs.filter(q):
            if str(su.status or "active").lower() not in _INACTIVE_USER_STATES:
                return True
        return False

    def _record_verification_failure(
        self,
        organization_id: Any,
        system: Optional[System],
        email: str,
        access_level: str,
        ticket_id: str,
        provider: Any,
        target_obj: Any,
    ) -> None:
        msg = (
            f"Ticket {ticket_id} was marked completed, but active access for "
            f"'{email}' ({access_level}) still persists on {system.name if system else 'target system'}."
        )
        with transaction.atomic():
            if system is not None:
                DriftAlert.all_objects.get_or_create(
                    organization_id=organization_id,
                    system=system,
                    user_email=email if "@" in email else f"{email}@unresolved.local",
                    access_level=access_level,
                    status=DriftAlert.Status.OPEN,
                    defaults={"risk_level": DriftAlert.RiskLevel.HIGH, "details": msg},
                )
            AuditLog.all_objects.create(
                organization_id=organization_id,
                event_type="remediation.verification_failed",
                actor=None,
                content_type=ContentType.objects.get_for_model(target_obj.__class__),
                object_id=str(target_obj.id),
                outcome=AuditLog.Outcome.FAILURE,
                metadata={"ticket_id": ticket_id, "email": email, "details": msg},
            )
        provider.add_comment(
            ticket_id,
            f"⚠️ Ohlad post-closure verification detected active access remaining: {msg}",
        )

    def reconcile_organization_tickets(
        self,
        organization_id: Any,
        ticket_id_filter: Optional[str] = None,
        known_status: Optional[str] = None,
    ) -> Dict[str, int]:
        """Reconcile open escalated ITSM tickets for `organization_id` with post-sync verification."""
        prev_org = get_current_organization_id()
        if organization_id is not None:
            set_current_organization_id(organization_id)

        stats = {
            "tickets_checked": 0,
            "lifecycle_reconciled": 0,
            "recommendations_verified": 0,
            "verification_failures": 0,
        }
        synced_ids: Set[int] = set()
        provider = resolve_tenant_itsm_provider(organization_id)

        try:
            act_qs = LifecycleAction.all_objects.select_related("user", "system").filter(
                organization_id=organization_id,
                status=LifecycleAction.Status.ESCALATED_TO_JIRA,
            )
            if ticket_id_filter:
                act_qs = act_qs.filter(ticket_id=ticket_id_filter)

            for act in act_qs:
                tid = str(act.ticket_id or "").strip()
                if tid in _SKIP_TICKETS:
                    continue
                stats["tickets_checked"] += 1
                t_status = known_status or provider.get_ticket_status(tid)
                if t_status.strip().lower() not in _COMPLETED_STATUSES:
                    continue

                self._sync_once(act.system, synced_ids)
                email = act.user.email if act.user_id else act.external_user_id
                if act.action_type == LifecycleAction.ActionType.REVOKE and self._has_active_account(
                    act.system, email, act.external_user_id
                ):
                    self._record_verification_failure(
                        organization_id, act.system, email, act.access_level, tid, provider, act
                    )
                    stats["verification_failures"] += 1
                    continue

                with transaction.atomic():
                    act.status = LifecycleAction.Status.RECONCILED
                    act.executed_at = timezone.now()
                    log = dict(act.execution_log or {})
                    log["ticket_status"] = t_status
                    log["verified_at"] = act.executed_at.isoformat()
                    act.execution_log = log
                    act.save(update_fields=["status", "executed_at", "execution_log"])
                    AuditLog.all_objects.create(
                        organization_id=organization_id,
                        event_type="remediation.ticket_verified",
                        actor=None,
                        content_type=ContentType.objects.get_for_model(LifecycleAction),
                        object_id=str(act.id),
                        outcome=AuditLog.Outcome.SUCCESS,
                        metadata={"ticket_id": tid, "system": act.system.name, "email": email},
                    )
                provider.add_comment(
                    tid, f"✅ Ohlad verified remediation on {act.system.name} for {email}."
                )
                stats["lifecycle_reconciled"] += 1

            rec_qs = Recommendation.all_objects.select_related("user", "campaign").filter(
                organization_id=organization_id,
                remediation_verified=False,
            ).exclude(remediation_ticket_id__isnull=True).exclude(remediation_ticket_id="")
            if ticket_id_filter:
                rec_qs = rec_qs.filter(remediation_ticket_id=ticket_id_filter)

            for rec in rec_qs:
                tid = str(rec.remediation_ticket_id or "").strip()
                if tid in _SKIP_TICKETS:
                    continue
                stats["tickets_checked"] += 1
                t_status = known_status or provider.get_ticket_status(tid)
                if t_status.strip().lower() not in _COMPLETED_STATUSES:
                    continue

                sys_id = rec.system_id or (rec.matching_evidence or {}).get("system_id")
                target_sys = (
                    rec.system
                    if rec.system_id
                    else (
                        System.all_objects.filter(id=sys_id, organization_id=organization_id).first()
                        if sys_id
                        else rec.campaign.target_systems.first()
                    )
                )
                self._sync_once(target_sys, synced_ids)
                email = rec.user.email if rec.user_id else (rec.user_email or "")
                ext_id = rec.user_id_external or email

                still_noncompliant = False
                if rec.ai_action == "REVOKE":
                    still_noncompliant = self._has_active_account(target_sys, email, ext_id)
                elif rec.ai_action == "DOWNGRADE" and target_sys is not None:
                    su_qs = SystemUser.all_objects.filter(system=target_sys)
                    if email:
                        su_qs = su_qs.filter(email__iexact=email)
                    elif ext_id:
                        su_qs = su_qs.filter(user_id=ext_id)
                    still_noncompliant = su_qs.filter(role__iexact=rec.access_level).exists()

                if still_noncompliant:
                    self._record_verification_failure(
                        organization_id,
                        target_sys,
                        email or ext_id,
                        rec.access_level,
                        tid,
                        provider,
                        rec,
                    )
                    stats["verification_failures"] += 1
                    continue

                with transaction.atomic():
                    rec.remediation_verified = True
                    rec.remediated_at = timezone.now()
                    if rec.ai_action == "REVOKE":
                        rec.status = Recommendation.RecommendationStatus.DEPROVISIONED
                    rec.save(update_fields=["remediation_verified", "remediated_at", "status"])
                    AuditLog.all_objects.create(
                        organization_id=organization_id,
                        event_type="remediation.ticket_verified",
                        actor=None,
                        content_type=ContentType.objects.get_for_model(Recommendation),
                        object_id=str(rec.id),
                        outcome=AuditLog.Outcome.SUCCESS,
                        metadata={"ticket_id": tid, "email": email or ext_id},
                    )
                provider.add_comment(
                    tid, f"✅ Ohlad verified access removal for {email or ext_id} and closed finding."
                )
                stats["recommendations_verified"] += 1

            return stats
        finally:
            if prev_org is not None:
                set_current_organization_id(prev_org)
            else:
                clear_current_organization_id()
