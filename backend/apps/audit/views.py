"""Tenant-isolated AuditLog, DriftAlert, and Webhook ViewSets."""

from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.mixins import TenantMixin
from apps.core.permissions import IsCompanyOrGlobalAdmin, IsGovernanceUser
from .models import AuditLog, DriftAlert, Webhook
from .serializers import AuditLogSerializer, DriftAlertSerializer, WebhookSerializer


class AuditLogViewSet(TenantMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only ViewSet for viewing and cryptographically verifying audit logs."""

    queryset = AuditLog.objects.all().order_by("-timestamp", "-id")
    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated, IsGovernanceUser]

    @action(detail=False, methods=["get"])
    def verify(self, request):
        """Verify integrity of the active tenant's SHA-256 hash-chained audit ledger."""
        qs = self.get_queryset()
        latest = qs.first()
        if not latest:
            return Response(
                {"verified": True, "entries_checked": 0, "head_hash": "0" * 64},
                status=status.HTTP_200_OK,
            )
        is_valid = latest.verify_chain()
        return Response(
            {
                "verified": is_valid,
                "entries_checked": qs.count(),
                "head_hash": latest.entry_hash,
            },
            status=status.HTTP_200_OK if is_valid else status.HTTP_409_CONFLICT,
        )


class DriftAlertViewSet(TenantMixin, viewsets.ModelViewSet):
    """ViewSet for reviewing and resolving out-of-band privilege drift alerts."""

    queryset = DriftAlert.objects.select_related("system").order_by("-detected_at")
    serializer_class = DriftAlertSerializer
    permission_classes = [permissions.IsAuthenticated, IsGovernanceUser]
    http_method_names = ["get", "patch", "head", "options"]


class WebhookViewSet(TenantMixin, viewsets.ModelViewSet):
    """Tenant-isolated ViewSet for outbound notifications (admin-only writes)."""

    queryset = Webhook.objects.all()
    serializer_class = WebhookSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated(), IsGovernanceUser()]
        return [permissions.IsAuthenticated(), IsCompanyOrGlobalAdmin()]

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """Send an SSRF-safe test ping to the configured outbound webhook URL."""
        from django.utils import timezone

        from apps.core.utils.http_safety import SafeHTTPSession

        webhook = self.get_object()
        try:
            resp = SafeHTTPSession().post(
                webhook.url,
                json={
                    "event": "webhook.test_ping",
                    "timestamp": timezone.now().isoformat(),
                    "source": "Ohlad Security Governance",
                },
                timeout=10,
            )
            if 200 <= resp.status_code < 300:
                webhook.last_triggered_at = timezone.now()
                webhook.save(update_fields=["last_triggered_at", "updated_at"])
                return Response({"status": "delivered", "http_status": resp.status_code})
            return Response(
                {"error": f"Remote webhook returned HTTP {resp.status_code}."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except Exception as exc:
            return Response(
                {"error": f"Webhook delivery failed: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
