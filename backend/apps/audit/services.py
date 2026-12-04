"""Audit log recording and SSRF-hardened outbound webhook notification services."""

import logging
from typing import Any, Dict

from django.db import transaction
from django.utils import timezone

from apps.core.utils.http_safety import safe_http_request
from apps.systems.services.connectors.manifest import SSRFValidationError

from .models import AuditLog, Webhook

logger = logging.getLogger(__name__)


class AuditService:
    """Service for recording tamper-evident AuditLog entries."""

    @staticmethod
    def log(actor, event_type: str, target: Any, outcome: str = "SUCCESS", metadata=None) -> None:
        """Append a cryptographically chained AuditLog entry."""
        AuditLog.objects.create(
            actor=actor,
            event_type=event_type,
            target_resource=target,
            outcome=outcome,
            metadata=metadata or {},
        )


class NotificationService:
    """Service managing tenant outbound webhooks and SSRF-safe event delivery."""

    def get_all_webhooks(self):
        return Webhook.objects.all()

    def get_webhook_by_id(self, webhook_id: int) -> Webhook:
        return Webhook.objects.get(id=webhook_id)

    @transaction.atomic
    def create_webhook(self, **kwargs) -> Webhook:
        return Webhook.objects.create(**kwargs)

    @transaction.atomic
    def update_webhook(self, webhook_id: int, **kwargs) -> Webhook:
        webhook = self.get_webhook_by_id(webhook_id)
        for key, value in kwargs.items():
            setattr(webhook, key, value)
        webhook.save()
        return webhook

    @transaction.atomic
    def delete_webhook(self, webhook_id: int) -> None:
        webhook = self.get_webhook_by_id(webhook_id)
        webhook.delete()

    def dispatch_event(
        self, organization_id: Any, event_type: str, payload: Dict[str, Any]
    ) -> int:
        """Deliver an outbound event to all tenant webhooks subscribed to `event_type`."""
        if not organization_id:
            return 0

        webhooks = Webhook.all_objects.filter(organization_id=organization_id)
        envelope = {
            "event": event_type,
            "timestamp": timezone.now().isoformat(),
            "organization_id": str(organization_id),
            "data": payload,
        }
        delivered = 0
        for wh in webhooks:
            subscribed = wh.events if isinstance(wh.events, list) else []
            if event_type not in subscribed and "*" not in subscribed:
                continue
            try:
                resp = safe_http_request(
                    "post",
                    wh.url,
                    resolve_dns=True,
                    json=envelope,
                    timeout=10,
                )
                if 200 <= getattr(resp, "status_code", 0) < 300:
                    delivered += 1
            except SSRFValidationError as exc:
                logger.warning("Blocked unsafe outbound webhook URL %s: %s", wh.url, exc)
            except Exception as exc:
                logger.error("Failed outbound webhook delivery to %s: %s", wh.url, exc)
        return delivered
