"""Reviewer assignment and Slack campaign broadcast helpers for ReviewService."""

import logging
from typing import Any, Dict, List

from apps.core.context import get_current_organization_id
from apps.core.models import Organization
from apps.systems.services.slack_service import SlackService
from apps.users.models import User

from ..models import Campaign, Recommendation

logger = logging.getLogger(__name__)


def is_self_target_recommendation(rec: Recommendation, actor: Any) -> bool:
    """Return True if `actor` is the subject identity of `rec` (SoD self-review guard)."""
    if not actor or not getattr(actor, "is_authenticated", True):
        return False
    if getattr(actor, "is_superuser", False) or getattr(actor, "role", "") == "GLOBAL_ADMIN":
        return False
    if rec.user_id and str(rec.user_id) == str(actor.id):
        return True
    actor_email = (getattr(actor, "email", "") or "").strip().lower()
    if not actor_email:
        return False
    candidates = {
        (rec.user_email or "").strip().lower(),
        (rec.user.email if getattr(rec, "user", None) else "").strip().lower(),
        str((rec.matching_evidence or {}).get("email") or "").strip().lower(),
    }
    return actor_email in candidates


def assign_campaign_reviewers(
    campaign: Campaign, hris_data: List[Dict[str, Any]], requester: Any
) -> None:
    """Assign manager reviewers from HRIS data (falling back to requester) and DM once."""
    slack = SlackService()
    manager_map: Dict[str, str] = {}
    for user_data in hris_data:
        email = user_data.get("email")
        raw_data = user_data.get("raw_data") or {}
        manager_id = raw_data.get("manager_email") or raw_data.get("manager_id")
        if email and manager_id:
            manager_map[email.lower()] = str(manager_id)

    recommendations = Recommendation.objects.filter(campaign=campaign)
    notified_managers: set[str] = set()

    for rec in recommendations.select_related("user"):
        raw_email = (
            rec.user.email
            if rec.user
            else (rec.user_email or (rec.matching_evidence or {}).get("email") or "")
        )
        user_email = raw_email.lower().strip()
        manager_identifier = manager_map.get(user_email) if user_email else None
        reviewer = (
            User.objects.filter(email__iexact=manager_identifier).first()
            if manager_identifier
            else None
        )
        final_reviewer = reviewer or requester
        rec.reviewer = final_reviewer
        rec.save()

        if final_reviewer and final_reviewer.email not in notified_managers:
            slack_id = slack.lookup_user_by_email(final_reviewer.email)
            if slack_id:
                slack.send_message(
                    channel=slack_id,
                    text=(
                        f"Hello {final_reviewer.name}! You have been assigned as a reviewer for: "
                        f"*{campaign.name}*.\nPlease use the Ohlad portal or CLI to complete sign-offs."
                    ),
                )
            notified_managers.add(final_reviewer.email)


def notify_campaign_initiation(campaign: Campaign) -> None:
    """Broadcast campaign start to the organization's configured Slack notification channel."""
    org_id = get_current_organization_id()
    if not org_id:
        return
    try:
        org_config = Organization.objects.filter(id=org_id).first()
        if org_config and org_config.slack_notification_channel:
            systems_str = ", ".join([s.name for s in campaign.target_systems.all()])
            message = (
                f"🚨 *NEW ACCESS REVIEW INITIATED*\n"
                f"Campaign: *{campaign.name}*\n"
                f"Systems in scope: {systems_str}\n"
                f"Assigned Reviewers have been notified via DM."
            )
            SlackService().send_message(channel=org_config.slack_notification_channel, text=message)
    except Exception as exc:
        logger.error("Failed to send initiation broadcast: %s", exc)
