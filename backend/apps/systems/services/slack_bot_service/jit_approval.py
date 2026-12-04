"""Separation-of-Duties interactive Slack JIT approval and denial handlers."""

from datetime import timedelta
from typing import Any, Dict

from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.reviews.models import TemporalAccessGrant
from apps.reviews.services.remediation.orchestrator import resolve_tenant_itsm_provider
from apps.users.models import User


class SlackJITApprovalMixin:
    """Mixin enforcing Separation-of-Duties approval/denial on staged JIT grants."""

    @transaction.atomic
    def approve_jit_grant(self, grant_id: int, approver_slack_id: str) -> Dict[str, Any]:
        """Approve a PENDING_APPROVAL JIT grant and verify downstream provisioning succeeded."""
        grant = TemporalAccessGrant.all_objects.select_related("user", "system").get(id=grant_id)
        approver = self._authorize_jit_reviewer(grant, approver_slack_id)

        set_current_organization_id(grant.organization_id)
        try:
            from apps.systems.services.connector_factory import ConnectorFactory

            connector = ConnectorFactory.get_connector(grant.system)
            provision_res = connector.provision_access(grant.user.email, grant.access_level)
            prov_ok = (
                provision_res.get("status") == "success"
                if isinstance(provision_res, dict)
                else bool(provision_res)
            )
            now = timezone.now()

            if not prov_ok:
                raw_status = (
                    provision_res.get("status", "provision_failed")
                    if isinstance(provision_res, dict)
                    else "provision_failed"
                )
                provider = resolve_tenant_itsm_provider(grant.organization_id)
                ticket_id = provider.create_ticket(
                    summary=f"Manual JIT Grant: {grant.user.email} -> {grant.system.name} ({grant.access_level})",
                    description=(
                        f"Approved by: {approver.email}\n"
                        f"Justification: {grant.justification}\n"
                        f"Connector status: {provision_res}"
                    ),
                )
                grant.approved_by = approver
                grant.approved_at = now
                if ticket_id:
                    grant.helpdesk_ticket_id = ticket_id
                grant.save()

                AuditLog.objects.create(
                    event_type="jit_access.provision_escalated",
                    actor=approver,
                    target_resource=grant.system,
                    outcome=AuditLog.Outcome.FAILURE if raw_status == "failed" else AuditLog.Outcome.SUCCESS,
                    metadata={
                        "grant_id": grant.id,
                        "requester": grant.user.email,
                        "ticket_id": grant.helpdesk_ticket_id,
                        "provision_result": (
                            provision_res if isinstance(provision_res, dict) else {"result": str(provision_res)}
                        ),
                    },
                    organization_id=grant.organization_id,
                )
                if grant.user.slack_id:
                    self.slack.send_message(
                        channel=grant.user.slack_id,
                        text=(
                            f"⚠️ *JIT Approval Recorded — Manual Fulfillment Required*\n"
                            f"*{grant.system.name}* (`{grant.access_level}`) could not be provisioned automatically "
                            f"(Ticket: `{grant.helpdesk_ticket_id or 'Pending'}`)."
                        ),
                    )
                return {
                    "status": raw_status if raw_status == "manual_required" else "provision_failed",
                    "grant_id": grant.id,
                    "ticket_id": grant.helpdesk_ticket_id,
                }

            duration = max(grant.expires_at - grant.granted_at, timedelta(minutes=15))
            grant.status = TemporalAccessGrant.Status.ACTIVE
            grant.approved_by = approver
            grant.approved_at = now
            grant.granted_at = now
            grant.expires_at = now + duration
            grant.save()

            AuditLog.objects.create(
                event_type="jit_access.approved",
                actor=approver,
                target_resource=grant.system,
                outcome=AuditLog.Outcome.SUCCESS,
                metadata={
                    "grant_id": grant.id,
                    "requester": grant.user.email,
                    "access_level": grant.access_level,
                    "ticket_id": grant.helpdesk_ticket_id,
                    "provision_result": (
                        provision_res
                        if isinstance(provision_res, dict)
                        else {"result": str(provision_res)}
                    ),
                },
                organization_id=grant.organization_id,
            )

            if grant.user.slack_id:
                self.slack.send_message(
                    channel=grant.user.slack_id,
                    text=(
                        f"✅ *Temporal Access Granted*\n"
                        f"• *System:* *{grant.system.name}* (`{grant.access_level}`)\n"
                        f"• *Approved By:* `{approver.email}`\n"
                        f"• *Expires At:* {grant.expires_at.strftime('%Y-%m-%d %H:%M:%S')} UTC"
                    ),
                )
            return {"status": "approved", "grant_id": grant.id}
        finally:
            clear_current_organization_id()

    @transaction.atomic
    def deny_jit_grant(self, grant_id: int, approver_slack_id: str) -> Dict[str, Any]:
        """Deny a PENDING_APPROVAL JIT grant without provisioning downstream access."""
        grant = TemporalAccessGrant.all_objects.select_related("user", "system").get(id=grant_id)
        approver = self._authorize_jit_reviewer(grant, approver_slack_id)

        grant.status = TemporalAccessGrant.Status.DENIED
        grant.approved_by = approver
        grant.approved_at = timezone.now()
        grant.save()

        AuditLog.objects.create(
            event_type="jit_access.denied",
            actor=approver,
            target_resource=grant.system,
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={"grant_id": grant.id, "requester": grant.user.email},
            organization_id=grant.organization_id,
        )
        if grant.user.slack_id:
            self.slack.send_message(
                channel=grant.user.slack_id,
                text=(
                    f"❌ *Temporal Access Denied*\n"
                    f"Your request for `{grant.access_level}` on *{grant.system.name}* was denied."
                ),
            )
        return {"status": "denied", "grant_id": grant.id}

    @staticmethod
    def _authorize_jit_reviewer(grant: TemporalAccessGrant, approver_slack_id: str) -> User:
        """Verify approver exists in tenant, is not the requester (SoD), and holds privileges."""
        approver = User.objects.filter(
            slack_id=approver_slack_id,
            organization_id=grant.organization_id,
            is_active=True,
        ).first()
        if not approver:
            raise PermissionError("Approver is not an active authorized user in this organization.")
        if approver.id == grant.user_id:
            raise PermissionError(
                "Separation of Duties violation: self-approval of JIT access is prohibited."
            )
        is_owner = bool(
            grant.system.system_owner_slack_id
            and grant.system.system_owner_slack_id == approver_slack_id
        )
        if approver.role not in ("GLOBAL_ADMIN", "COMPANY_ADMIN", "ANALYST") and not is_owner:
            raise PermissionError("Approver lacks privileges to approve JIT access for this system.")
        if grant.status != TemporalAccessGrant.Status.PENDING_APPROVAL:
            raise ValueError(f"Grant {grant.id} is in status {grant.status}, not PENDING_APPROVAL.")
        return approver
