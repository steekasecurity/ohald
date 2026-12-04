"""DRF Serializers for Reviews, Policies, Deprovisioning, and Automated JML Lifecycle."""

from rest_framework import serializers

from apps.core.serializers import TenantModelSerializer
from apps.systems.models import DiscoveredSystem
from .models import (
    Campaign,
    CampaignSchedule,
    GlobalPolicy,
    LifecycleAction,
    PendingDeprovisioning,
    Recommendation,
)


class CampaignSerializer(TenantModelSerializer):
    """Tenant-bound Campaign serializer."""

    class Meta:
        model = Campaign
        fields = "__all__"


class CampaignScheduleSerializer(TenantModelSerializer):
    """Tenant-bound CampaignSchedule serializer."""

    class Meta:
        model = CampaignSchedule
        fields = "__all__"


class RecommendationSerializer(TenantModelSerializer):
    """Tenant-bound Recommendation serializer supporting both HRIS-matched and orphan accounts."""

    user_email = serializers.SerializerMethodField()
    user_name = serializers.SerializerMethodField()
    system_name = serializers.SerializerMethodField()

    class Meta:
        model = Recommendation
        fields = "__all__"
        read_only_fields = [
            "campaign",
            "system",
            "user",
            "is_privileged",
            "reviewed_at",
            "remediation_verified",
            "remediated_at",
            "remediation_ticket_id",
        ]

    def get_system_name(self, obj: Recommendation) -> str:
        if getattr(obj, "system_id", None) and getattr(obj, "system", None):
            return obj.system.name
        return (obj.matching_evidence or {}).get("system_name", "")

    def get_user_email(self, obj: Recommendation) -> str:
        if getattr(obj, "user", None):
            return obj.user.email
        return getattr(obj, "user_email", None) or (obj.matching_evidence or {}).get(
            "email", obj.user_id_external or "unknown"
        )

    def get_user_name(self, obj: Recommendation) -> str:
        if getattr(obj, "user", None):
            return obj.user.name
        return (obj.matching_evidence or {}).get("name") or self.get_user_email(obj)


class PendingDeprovisioningSerializer(TenantModelSerializer):
    """Read-only serializer for PendingDeprovisioning strong-gate items."""

    user_name = serializers.SerializerMethodField()
    user_email = serializers.SerializerMethodField()
    system_name = serializers.SerializerMethodField()

    class Meta:
        model = PendingDeprovisioning
        fields = [
            "id",
            "recommendation",
            "user_name",
            "user_email",
            "system_name",
            "status",
            "approved_by",
            "approved_at",
            "requested_at",
            "execution_log",
        ]
        read_only_fields = fields

    def get_user_name(self, obj: PendingDeprovisioning) -> str:
        rec = obj.recommendation
        if getattr(rec, "user", None):
            return rec.user.name
        return (rec.matching_evidence or {}).get("name") or self.get_user_email(obj)

    def get_user_email(self, obj: PendingDeprovisioning) -> str:
        rec = obj.recommendation
        if getattr(rec, "user", None):
            return rec.user.email
        return getattr(rec, "user_email", None) or (rec.matching_evidence or {}).get(
            "email", rec.user_id_external or "unknown"
        )

    def get_system_name(self, obj: PendingDeprovisioning) -> str:
        rec = obj.recommendation
        if getattr(rec, "system_id", None) and getattr(rec, "system", None):
            return rec.system.name
        return (rec.matching_evidence or {}).get("system_name", "Unknown")


class GlobalPolicySerializer(TenantModelSerializer):
    """Tenant-bound serializer for CISO Global Policies (prevents org_id forgery)."""

    class Meta:
        model = GlobalPolicy
        fields = "__all__"


class LifecycleActionSerializer(TenantModelSerializer):
    """Read-only serializer for JML LifecycleAction queue items."""

    user_email = serializers.EmailField(source="user.email", read_only=True)
    system_name = serializers.CharField(source="system.name", read_only=True)

    class Meta:
        model = LifecycleAction
        fields = "__all__"
        read_only_fields = ["approved_by", "approved_at", "executed_at", "execution_log"]


class DiscoveredSystemSerializer(TenantModelSerializer):
    """Serializer for shadow systems discovered via cloud/SaaS hubs."""

    source_system = serializers.CharField(source="source_hub.name", read_only=True)

    class Meta:
        model = DiscoveredSystem
        fields = [
            "id",
            "name",
            "external_id",
            "system_type",
            "source_system",
            "status",
            "discovered_at",
        ]
