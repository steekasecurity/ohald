"""DRF serializers for Systems, Accounts, Verifications, and Ingestion (write-only secrets)."""

import json

from rest_framework import serializers

from apps.core.serializers import TenantModelSerializer
from .models import ExtractionVerification, System, SystemAccount


class SystemAccountSerializer(TenantModelSerializer):
    """Serializer for child cloud/SaaS accounts under a System."""

    class Meta:
        model = SystemAccount
        fields = ["id", "system", "account_id", "name", "status", "metadata"]
        extra_kwargs = {"system": {"required": False}}


class ExtractionVerificationSerializer(TenantModelSerializer):
    """Read-only serializer for staged AI evidence extractions."""

    system_name = serializers.CharField(source="sync_request.system.name", read_only=True)

    class Meta:
        model = ExtractionVerification
        fields = [
            "id",
            "system_name",
            "evidence_url",
            "extracted_data",
            "metadata",
            "status",
            "verified_by",
            "verified_at",
            "created_at",
        ]
        read_only_fields = fields


class SystemSerializer(TenantModelSerializer):
    """System serializer enforcing write-only encrypted credentials (never returned in API reads)."""

    accounts = SystemAccountSerializer(many=True, required=False)
    has_credentials = serializers.SerializerMethodField()
    credentials = serializers.JSONField(write_only=True, required=False)

    class Meta:
        model = System
        fields = "__all__"

    def get_has_credentials(self, obj: System) -> bool:
        raw = (obj.credentials or "").strip()
        return bool(raw and raw != "{}")

    def _normalize_credentials(self, raw_creds) -> str:
        if raw_creds is None:
            return "{}"
        if isinstance(raw_creds, str):
            return raw_creds
        return json.dumps(raw_creds)

    def create(self, validated_data):
        accounts_data = validated_data.pop("accounts", [])
        validated_data["credentials"] = self._normalize_credentials(
            validated_data.get("credentials", "{}")
        )
        system = System.objects.create(**validated_data)
        for account_data in accounts_data:
            SystemAccount.objects.create(
                system=system, organization_id=system.organization_id, **account_data
            )
        return system

    def update(self, instance: System, validated_data):
        accounts_data = validated_data.pop("accounts", None)
        if "credentials" in validated_data:
            raw_creds = validated_data.pop("credentials")
            if raw_creds not in (None, "", {}):
                instance.credentials = self._normalize_credentials(raw_creds)
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        instance.save()
        if accounts_data is not None:
            for account_data in accounts_data:
                SystemAccount.objects.update_or_create(
                    system=instance,
                    account_id=account_data.get("account_id"),
                    defaults={**account_data, "organization_id": instance.organization_id},
                )
        return instance


class SystemIngestSerializer(serializers.Serializer):
    """Validates JSON or CSV push ingestion payloads."""

    data = serializers.JSONField(required=True)
    format = serializers.ChoiceField(choices=["json", "csv"], default="json")

    def validate(self, attrs):
        fmt = attrs.get("format", "json")
        value = attrs.get("data")
        if fmt == "csv":
            if not isinstance(value, (str, list)):
                raise serializers.ValidationError(
                    {"data": "CSV data must be a CSV string or list of row dicts."}
                )
        elif not isinstance(value, (list, dict)):
            raise serializers.ValidationError({"data": "Data must be a JSON object or list."})
        return attrs
