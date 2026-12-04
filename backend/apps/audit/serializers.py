"""DRF serializers for AuditLog, DriftAlert, and SSRF-validated tenant Webhooks."""

from rest_framework import serializers

from apps.core.serializers import TenantModelSerializer
from apps.systems.services.connectors.manifest import ConnectorManifest, SSRFValidationError
from .models import AuditLog, DriftAlert, Webhook


class AuditLogSerializer(serializers.ModelSerializer):
    """Read-only serializer for cryptographically hash-chained AuditLog entries."""

    actor_email = serializers.EmailField(source="actor.email", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = "__all__"


class DriftAlertSerializer(TenantModelSerializer):
    """Serializer for out-of-band privilege drift alerts."""

    system_name = serializers.CharField(source="system.name", read_only=True)

    class Meta:
        model = DriftAlert
        fields = "__all__"
        read_only_fields = ("detected_at", "system", "user_email", "access_level", "details")


class WebhookSerializer(TenantModelSerializer):
    """Tenant-bound Webhook serializer with outbound SSRF validation."""

    class Meta:
        model = Webhook
        fields = "__all__"

    def validate_url(self, value: str) -> str:
        try:
            return ConnectorManifest.validate_safe_url(value, resolve_dns=False)
        except SSRFValidationError as exc:
            raise serializers.ValidationError(str(exc)) from exc
