"""Celery background tasks for scheduled access reviews and temporal JIT grant expiration."""

import logging
from datetime import timedelta

from celery import shared_task
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core.context import (
    clear_current_organization_id,
    set_current_organization_id,
    set_deny_all_context,
)
from apps.reviews.models import CampaignSchedule, TemporalAccessGrant
from apps.reviews.services.review_service import ReviewService
from apps.systems.services.connector_factory import ConnectorFactory
from apps.systems.services.slack_bot_service import SlackBotService

logger = logging.getLogger(__name__)


@shared_task
def process_schedules() -> int:
    """Process automated review schedules across all tenant organizations."""
    set_deny_all_context(False)
    clear_current_organization_id()

    now = timezone.now()
    due_schedules = list(
        CampaignSchedule.all_objects.filter(is_active=True, next_run__lte=now)
    )
    review_service = ReviewService()
    processed = 0

    for schedule in due_schedules:
        logger.info(f"Processing schedule: {schedule.name}")
        try:
            set_current_organization_id(schedule.organization_id)
            system_ids = list(schedule.target_systems.values_list("id", flat=True))
            review_service.start_review(
                name=schedule.name,
                system_ids=system_ids,
                requester=None,
                review_scope=schedule.review_scope,
            )
            schedule.last_run = now
            schedule.next_run = calculate_next_run(now, schedule.frequency)
            schedule.save()
            processed += 1
        except Exception as e:
            logger.error(f"Failed to process schedule {schedule.name}: {e}", exc_info=True)
        finally:
            clear_current_organization_id()

    return processed


def calculate_next_run(current_run, frequency: str):
    """Calculate the next run timestamp based on frequency."""
    days_map = {
        CampaignSchedule.Frequency.DAILY: 1,
        CampaignSchedule.Frequency.WEEKLY: 7,
        CampaignSchedule.Frequency.MONTHLY: 30,
        CampaignSchedule.Frequency.QUARTERLY: 90,
        CampaignSchedule.Frequency.SEMI_ANNUAL: 182,
    }
    return current_run + timedelta(days=days_map.get(frequency, 30))


@shared_task
def auto_expire_access_grants() -> int:
    """Scan and automatically revoke expired temporal JIT access grants across tenants."""
    set_deny_all_context(False)
    clear_current_organization_id()

    now = timezone.now()
    expired_grants = list(
        TemporalAccessGrant.all_objects.select_related("user", "system").filter(
            status=TemporalAccessGrant.Status.ACTIVE,
            expires_at__lte=now,
        )
    )

    if not expired_grants:
        logger.info("No expired temporal access grants found.")
        return 0

    logger.warning(f"Found {len(expired_grants)} expired grants. Starting auto-revocation...")
    slack_bot = SlackBotService()
    grant_ct = ContentType.objects.get_for_model(TemporalAccessGrant)
    revoked_count = 0

    for grant in expired_grants:
        try:
            set_current_organization_id(grant.organization_id)
            connector = ConnectorFactory.get_connector(grant.system)
            revocation_res = connector.revoke_access(grant.user.email, grant.access_level)
            logger.info(
                f"Auto-revocation result for {grant.user.email} on {grant.system.name}: {revocation_res}"
            )

            serializable_res = (
                revocation_res if isinstance(revocation_res, dict) else {"raw": str(revocation_res)}
            )
            revoked_ok = (
                revocation_res.get("status") == "success"
                if isinstance(revocation_res, dict)
                else bool(revocation_res)
            )

            if not revoked_ok:
                from apps.reviews.services.remediation.orchestrator import (
                    resolve_tenant_itsm_provider,
                )

                grant.remediation_verified = False
                if not grant.helpdesk_ticket_id or not str(grant.helpdesk_ticket_id).startswith("ITSM"):
                    provider = resolve_tenant_itsm_provider(grant.organization_id)
                    grant.helpdesk_ticket_id = provider.create_ticket(
                        summary=f"URGENT: Expired JIT Revocation Failed for {grant.user.email}",
                        description=(
                            f"System: {grant.system.name}\nRole: {grant.access_level}\n"
                            f"Result: {serializable_res}"
                        ),
                        priority="Critical",
                    )
                grant.save(update_fields=["remediation_verified", "helpdesk_ticket_id"])
                AuditLog.all_objects.create(
                    event_type="jit_access.expiry_failed",
                    actor=None,
                    content_type=grant_ct,
                    object_id=str(grant.id),
                    outcome=AuditLog.Outcome.FAILURE,
                    metadata={
                        "user_email": grant.user.email,
                        "system": grant.system.name,
                        "access_level": grant.access_level,
                        "ticket_id": grant.helpdesk_ticket_id,
                        "revocation_result": serializable_res,
                    },
                    organization_id=grant.organization_id,
                )
                continue

            grant.status = TemporalAccessGrant.Status.EXPIRED
            grant.remediation_verified = True
            grant.save()

            AuditLog.all_objects.create(
                event_type="jit_access.expired",
                actor=None,
                content_type=grant_ct,
                object_id=str(grant.id),
                outcome=AuditLog.Outcome.SUCCESS,
                metadata={
                    "user_email": grant.user.email,
                    "system": grant.system.name,
                    "access_level": grant.access_level,
                    "ticket_id": grant.helpdesk_ticket_id,
                    "revocation_result": serializable_res,
                },
                organization_id=grant.organization_id,
            )

            expiry_msg = (
                f"⚠️ *Notice: Temporal Access Expired*\n"
                f"Your temporary access to *{grant.system.name}* (Role: `{grant.access_level}`) has expired and was automatically revoked.\n"
                f"• *Ticket Reference:* `{grant.helpdesk_ticket_id}`"
            )
            if grant.user.slack_id:
                slack_bot.slack.send_message(channel=grant.user.slack_id, text=expiry_msg)

            revoked_count += 1
        except Exception as e:
            logger.error(f"Failed to auto-revoke access for grant {grant.id}: {e}")
        finally:
            clear_current_organization_id()

    return revoked_count


@shared_task
def reconcile_remediation_tickets() -> int:
    """Poll open Jira/ServiceNow remediation tickets across tenants and verify access removal."""
    from apps.core.models import Organization
    from apps.reviews.services.remediation.ticket_tracker import TicketRemediationTracker

    set_deny_all_context(False)
    clear_current_organization_id()
    tracker = TicketRemediationTracker()
    reconciled_total = 0

    for org_id in Organization.objects.values_list("id", flat=True):
        try:
            res = tracker.reconcile_organization_tickets(org_id)
            reconciled_total += res["lifecycle_reconciled"] + res["recommendations_verified"]
        except Exception as exc:
            logger.error("Ticket reconciliation failed for org %s: %s", org_id, exc)
        finally:
            clear_current_organization_id()
    return reconciled_total


@shared_task
def sweep_expired_exception_approvals() -> int:
    """Auto-revoke manual review exception approvals whose `expires_at` has elapsed."""
    from apps.core.models import Organization

    set_deny_all_context(False)
    clear_current_organization_id()
    review_service = ReviewService()
    swept_total = 0

    for org_id in Organization.objects.values_list("id", flat=True):
        try:
            set_current_organization_id(org_id)
            res = review_service.sweep_expired_approvals()
            swept_total += res.get("expired_count", 0)
        except Exception as exc:
            logger.error("Exception expiry sweep failed for org %s: %s", org_id, exc)
        finally:
            clear_current_organization_id()
    return swept_total


@shared_task
def send_pending_sync_reminders() -> int:
    """Send 3-strike Slack reminders for pending disconnected SystemSyncRequests."""
    from apps.systems.models import SystemSyncRequest
    from apps.systems.services.sync_service import SystemSyncService

    set_deny_all_context(False)
    clear_current_organization_id()
    svc = SystemSyncService()
    reminded = 0
    pending_reqs = list(
        SystemSyncRequest.all_objects.filter(status=SystemSyncRequest.Status.PENDING)
    )
    for req in pending_reqs:
        try:
            set_current_organization_id(req.organization_id)
            svc.send_reminder(req.id)
            reminded += 1
        except Exception as exc:
            logger.error("Failed to send sync reminder for request %s: %s", req.id, exc)
        finally:
            clear_current_organization_id()
    return reminded
