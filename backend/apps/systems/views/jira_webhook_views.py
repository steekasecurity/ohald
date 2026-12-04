"""HMAC-verified inbound Atlassian Jira remediation webhook endpoint."""

import hashlib
import hmac
from typing import Any, Mapping

from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.reviews.services.remediation.ticket_tracker import TicketRemediationTracker
from apps.systems.models import System
from apps.systems.services.identity_webhook_parser import extract_webhook_secret


def _verify_jira_signature(system: System, raw_body: bytes, headers: Mapping[str, Any]) -> bool:
    """Verify Atlassian Automation/Cloud `X-Hub-Signature: sha256=<hex>` or shared secret header."""
    secret = extract_webhook_secret(system)
    if not secret:
        return False
    lower = {str(k).lower(): str(v) for k, v in headers.items() if v is not None}
    for hdr_name in ("x-hub-signature", "x-hub-signature-256"):
        sig = lower.get(hdr_name, "")
        if sig.startswith("sha256="):
            expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
            return hmac.compare_digest(expected, sig.split("=", 1)[1])
    direct_tok = lower.get("x-atlassian-webhook-secret", "")
    if direct_tok and hmac.compare_digest(secret, direct_tok):
        return True
    return False


class JiraRemediationWebhookView(APIView):
    """Receives signed `jira:issue_updated` webhooks and triggers closed-loop verification."""

    authentication_classes: list = []
    permission_classes = [permissions.AllowAny]
    tracker = TicketRemediationTracker()

    def post(self, request, system_id: int):
        system = System.all_objects.filter(
            id=system_id,
            connector_type__in=[System.ConnectorType.JIRA, System.ConnectorType.SERVICENOW],
            status=System.SystemStatus.ACTIVE,
        ).first()
        if system is None:
            return Response({"error": "Ticketing system not found."}, status=status.HTTP_404_NOT_FOUND)

        if not _verify_jira_signature(system, request.body or b"", request.headers):
            return Response(
                {"error": "Invalid or missing Jira webhook signature."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        payload = request.data if isinstance(request.data, dict) else {}
        issue = payload.get("issue") if isinstance(payload.get("issue"), dict) else {}
        issue_key = str(issue.get("key") or payload.get("ticket_id") or "").strip()
        status_name = str(
            (((issue.get("fields") or {}).get("status") or {}).get("name"))
            or payload.get("status")
            or ""
        ).strip()

        if not issue_key:
            return Response({"status": "ignored", "reason": "no_issue_key"}, status=status.HTTP_200_OK)

        summary = self.tracker.reconcile_organization_tickets(
            organization_id=system.organization_id,
            ticket_id_filter=issue_key,
            known_status=status_name or None,
        )
        return Response({"status": "processed", "ticket_id": issue_key, **summary}, status=status.HTTP_200_OK)
