"""Cryptographically verified inbound Identity Lifecycle Webhook service (Google Workspace / IdPs)."""

import logging
from typing import Any, Dict, Optional

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services import NotificationService
from apps.core.context import (
    clear_current_organization_id,
    get_current_organization_id,
    set_current_organization_id,
)
from apps.reviews.services.lifecycle.jml_service import JMLAutomationService
from apps.systems.models import System, SystemUser
from apps.systems.services.identity_webhook_parser import (
    parse_identity_lifecycle_payload,
    verify_identity_webhook_signature,
)
from apps.users.models import User

logger = logging.getLogger(__name__)

__all__ = [
    "IdentityWebhookService",
    "parse_identity_lifecycle_payload",
    "verify_identity_webhook_signature",
]


class IdentityWebhookService:
    """Processes verified IdP push notifications into real-time JML provisioning/deprovisioning."""

    def record_invalid_signature(self, system: System, source_ip: Optional[str] = None) -> None:
        """Append a tamper-evident FAILURE AuditLog entry when signature verification fails."""
        AuditLog.all_objects.create(
            event_type="identity_webhook.signature_invalid",
            actor=None,
            content_type=ContentType.objects.get_for_model(System),
            object_id=str(system.id),
            outcome=AuditLog.Outcome.FAILURE,
            metadata={"system": system.name, "source_ip": source_ip or "unknown"},
            organization_id=system.organization_id,
        )

    def process_identity_event(
        self, system: System, payload: Dict[str, Any], actor: Any = None
    ) -> Dict[str, Any]:
        """Parse an IdP event, upsert tenant identity state, and execute JML policies."""
        parsed = parse_identity_lifecycle_payload(payload)
        email = parsed["email"]
        if not email or "@" not in email:
            raise ValueError("Webhook payload missing valid user email.")

        prev_org = get_current_organization_id()
        if system.organization_id is not None:
            set_current_organization_id(system.organization_id)

        try:
            with transaction.atomic():
                existing_user = User.objects.filter(email__iexact=email).first()
                if existing_user is not None and (
                    existing_user.role == User.Role.GLOBAL_ADMIN
                    or (
                        existing_user.organization_id is not None
                        and existing_user.organization_id != system.organization_id
                    )
                ):
                    raise PermissionError("Cross-tenant or Global Admin identity mutation denied.")

                is_new = existing_user is None
                was_active = bool(existing_user.is_active) if existing_user else False
                old_dept = existing_user.department if existing_user else None
                old_title = existing_user.title if existing_user else None

                if existing_user is None:
                    user = User(
                        email=email,
                        name=parsed["name"] or email.split("@")[0].replace(".", " ").title(),
                        role=User.Role.EMPLOYEE,
                        department=parsed["department"],
                        title=parsed["title"],
                        manager_email=parsed["manager_email"],
                        is_active=parsed["is_active"],
                        organization_id=system.organization_id,
                    )
                    user.set_unusable_password()
                    user.save()
                else:
                    user = existing_user
                    if parsed["name"]:
                        user.name = str(parsed["name"])
                    if parsed["department"]:
                        user.department = str(parsed["department"])
                    if parsed["title"]:
                        user.title = str(parsed["title"])
                    if parsed["manager_email"]:
                        user.manager_email = str(parsed["manager_email"])
                    user.is_active = parsed["is_active"]
                    user.save()

                SystemUser.all_objects.update_or_create(
                    system=system,
                    user_id=email,
                    defaults={
                        "name": user.name,
                        "email": email,
                        "department": user.department,
                        "title": user.title,
                        "status": "active" if user.is_active else "suspended",
                        "raw_data": {"last_webhook_event": parsed["raw_event"]},
                        "organization_id": system.organization_id,
                    },
                )
                system.last_sync = timezone.now()
                system.save(update_fields=["last_sync"])

                jml = JMLAutomationService().process_hris_transition(
                    user=user,
                    is_new=is_new,
                    was_active=was_active,
                    old_department=old_dept,
                    old_title=old_title,
                )

                transition = (
                    "LEAVER"
                    if jml["leaver"]
                    else ("JOINER" if jml["joiner"] else ("MOVER" if jml["mover"] else "NO_CHANGE"))
                )
                summary = {
                    "status": "processed",
                    "system": system.name,
                    "email": email,
                    "event": parsed["raw_event"],
                    "is_active": user.is_active,
                    "transition": transition,
                    "actions_created": len(jml["actions"]),
                }
                AuditLog.all_objects.create(
                    event_type="identity_webhook.processed",
                    actor=actor,
                    content_type=ContentType.objects.get_for_model(System),
                    object_id=str(system.id),
                    outcome=AuditLog.Outcome.SUCCESS,
                    metadata=summary,
                    organization_id=system.organization_id,
                )

            NotificationService().dispatch_event(
                system.organization_id, "identity.lifecycle_triggered", summary
            )
            return summary
        finally:
            if prev_org is not None:
                set_current_organization_id(prev_org)
            else:
                clear_current_organization_id()
