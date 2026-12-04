"""Core DRF serializers including tenant-bound base serializer preventing org_id forgery."""

from rest_framework import serializers

from apps.core.context import get_current_organization_id
from .models import Organization


class TenantModelSerializer(serializers.ModelSerializer):
    """Base serializer forcing `organization_id` to caller's tenant for non-Global-Admins."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context.get("request")
        user = getattr(request, "user", None) if request else None
        is_global = bool(
            user
            and user.is_authenticated
            and (getattr(user, "role", "") == "GLOBAL_ADMIN" or getattr(user, "is_superuser", False))
        )
        if not is_global:
            caller_org = getattr(user, "organization_id", None) or get_current_organization_id()
            if caller_org is not None and "organization_id" in self.fields:
                attrs["organization_id"] = caller_org
            elif "organization_id" in attrs:
                attrs.pop("organization_id", None)

        # Prevent cross-tenant FK assignment on User / System / Campaign fields
        caller_org = getattr(user, "organization_id", None) if user and not is_global else None
        if caller_org is not None:
            for field_name, val in list(attrs.items()):
                items = val if isinstance(val, (list, tuple)) else [val]
                for item in items:
                    target_org = getattr(item, "organization_id", None)
                    if target_org is not None and str(target_org) != str(caller_org):
                        raise serializers.ValidationError(
                            {field_name: "Cross-tenant resource reference is forbidden."}
                        )
        return attrs


class OrganizationSerializer(serializers.ModelSerializer):
    """Serializer for tenant Organization configuration."""

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "slack_notification_channel",
            "teams_notification_channel",
            "teams_tenant_id",
            "teams_client_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
