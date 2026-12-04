"""Conversational JIT Access intake, prompt-injection guardrails, and pending grant staging."""

from datetime import timedelta
from typing import Any, Dict, Optional

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.reviews.models import TemporalAccessGrant
from apps.systems.models import System
from apps.users.models import User


class SlackJITRequestMixin:
    """Mixin implementing JIT access request parsing and PENDING_APPROVAL staging."""

    def handle_access_request(self, slack_user_id: str, text: str) -> Dict[str, Any]:
        """Parse a conversational JIT access request and stage a PENDING_APPROVAL grant."""
        rate_key = f"slack_rate_limit:{slack_user_id}"
        requests_count = cache.get(rate_key, 0)
        if requests_count >= 5:
            limit_msg = (
                "⚠️ *Rate Limit Exceeded:* You have reached the limit of 5 requests per minute. "
                "Please wait before requesting again."
            )
            self.slack.send_message(channel=slack_user_id, text=limit_msg)
            return {"status": "error", "message": limit_msg}
        cache.set(rate_key, requests_count + 1, 60)

        user = User.objects.filter(slack_id=slack_user_id, is_active=True).first()
        if not user:
            err_msg = "⚠️ *Identity Unlinked:* Your Slack account is not linked to an active Ohlad user."
            self.slack.send_message(channel=slack_user_id, text=err_msg)
            return {"status": "error", "message": err_msg}

        set_current_organization_id(user.organization_id)
        try:
            from apps.reviews.services.llm import IntentParserService

            parsed = IntentParserService().parse_intent(text)
            intent = parsed.get("intent", "UNKNOWN")

            if intent == "HELP":
                systems = System.objects.filter(status=System.SystemStatus.ACTIVE)
                sys_list = "\n".join(
                    [f"• *{sys.name}* ({sys.connector_type})" for sys in systems]
                )
                help_msg = (
                    "🛡️ *Ohlad Conversational JIT Access Bot*\n"
                    "Request temporary, audited access with interactive security owner approval.\n\n"
                    "*Example:*\n"
                    '• "I need PowerUserAccess to AWS for 60 minutes to investigate prod latency"\n\n'
                    f"*Active Systems:*\n{sys_list or 'No active systems configured.'}"
                )
                self.slack.send_message(channel=slack_user_id, text=help_msg)
                return {"status": "help", "message": help_msg}

            if intent == "MALICIOUS" or parsed.get("guardrail_triggered"):
                guardrail_msg = (
                    "🚨 *Security Boundary Triggered*\n"
                    "Your request was blocked by security policy or prompt-injection guardrails.\n"
                    f"*Reason:* {parsed.get('guardrail_reason', 'Adversarial pattern matched.')}"
                )
                AuditLog.objects.create(
                    event_type="GUARDRAIL_TRIGGERED",
                    actor=user,
                    target_resource=user,
                    outcome=AuditLog.Outcome.FAILURE,
                    metadata={"query": text, "guardrail_reason": parsed.get("guardrail_reason")},
                    organization_id=user.organization_id,
                )
                self.slack.send_message(channel=slack_user_id, text=guardrail_msg)
                return {"status": "blocked", "message": guardrail_msg}

            if intent == "REQUEST_ACCESS":
                return self._stage_pending_jit_grant(user, slack_user_id, parsed)

            unknown_msg = (
                "❓ *Sorry, I didn't catch that.* Send `help` to view supported JIT access examples."
            )
            self.slack.send_message(channel=slack_user_id, text=unknown_msg)
            return {"status": "unknown", "message": unknown_msg}
        finally:
            clear_current_organization_id()

    def _stage_pending_jit_grant(
        self, user: User, slack_user_id: str, parsed: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create Helpdesk ticket, stage PENDING_APPROVAL grant, and notify approver."""
        system_name = parsed.get("target_system")
        requested_role = parsed.get("requested_role") or "StandardAccess"
        justification = parsed.get("justification") or "No justification provided"
        raw_duration = int(parsed.get("temporal_duration_minutes") or 120)
        duration_minutes = max(15, min(raw_duration, 480))

        if not system_name:
            err_msg = "⚠️ *Parsing Error:* Please specify which system you need access to."
            self.slack.send_message(channel=slack_user_id, text=err_msg)
            return {"status": "error", "message": err_msg}

        system = (
            System.objects.filter(name__icontains=system_name, status=System.SystemStatus.ACTIVE).first()
            or System.objects.filter(name__icontains=system_name).first()
        )
        if not system:
            err_msg = f"⚠️ *System Not Found:* Could not find system matching '{system_name}'."
            self.slack.send_message(channel=slack_user_id, text=err_msg)
            return {"status": "error", "message": err_msg}

        from apps.systems.services.helpdesk import HelpdeskService

        ticket_id = HelpdeskService().create_ticket(
            user.email, system.name, requested_role, justification
        )
        now = timezone.now()
        expires_at = now + timedelta(minutes=duration_minutes)

        with transaction.atomic():
            grant = TemporalAccessGrant.objects.create(
                user=user,
                system=system,
                access_level=requested_role,
                justification=justification,
                helpdesk_ticket_id=ticket_id,
                granted_at=now,
                expires_at=expires_at,
                status=TemporalAccessGrant.Status.PENDING_APPROVAL,
                organization_id=user.organization_id,
            )

        approver_channel = self._resolve_approver_channel(system, user)
        if approver_channel:
            self.slack.send_message(
                channel=approver_channel,
                text=f"🔐 JIT Approval Required: {user.email} -> {system.name} ({requested_role})",
                blocks=self._build_approval_card_blocks(grant, duration_minutes),
            )

        pending_msg = (
            f"⏳ *Access Request Pending Approval*\n"
            f"• *System:* *{system.name}* (`{requested_role}` for {duration_minutes}m)\n"
            f"• *Helpdesk Ticket:* `{ticket_id}`\n"
            f"An authorized approver has been notified."
        )
        self.slack.send_message(channel=slack_user_id, text=pending_msg)
        return {
            "status": "pending_approval",
            "message": pending_msg,
            "grant_id": grant.id,
            "ticket_id": ticket_id,
        }

    @staticmethod
    def _build_approval_card_blocks(
        grant: TemporalAccessGrant, duration_minutes: int
    ) -> list[Dict[str, Any]]:
        """Build Slack Block Kit interactive Approve/Deny buttons for a JIT grant."""
        return [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"🔐 *JIT Access Approval Required*\n"
                        f"• *Requester:* `{grant.user.email}`\n"
                        f"• *System:* *{grant.system.name}*\n"
                        f"• *Role:* `{grant.access_level}` ({duration_minutes}m)\n"
                        f"• *Ticket:* `{grant.helpdesk_ticket_id}`\n"
                        f"• *Justification:* {grant.justification}"
                    ),
                },
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Approve"},
                        "style": "primary",
                        "action_id": "jit_approve",
                        "value": str(grant.id),
                    },
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Deny"},
                        "style": "danger",
                        "action_id": "jit_deny",
                        "value": str(grant.id),
                    },
                ],
            },
        ]

    @staticmethod
    def _resolve_approver_channel(system: System, requester: User) -> Optional[str]:
        """Determine Slack channel or DM target for JIT approval notifications."""
        if system.system_owner_slack_id and system.system_owner_slack_id != requester.slack_id:
            return system.system_owner_slack_id
        fallback_channel = getattr(settings, "SLACK_APPROVAL_CHANNEL", None) or getattr(
            settings, "SLACK_DEFAULT_APPROVAL_CHANNEL", None
        )
        if fallback_channel:
            return fallback_channel
        peer_approver = (
            User.objects.filter(
                organization_id=requester.organization_id,
                role__in=("GLOBAL_ADMIN", "COMPANY_ADMIN", "ANALYST"),
                is_active=True,
            )
            .exclude(id=requester.id)
            .exclude(slack_id__isnull=True)
            .exclude(slack_id="")
            .first()
        )
        return peer_approver.slack_id if peer_approver else None
