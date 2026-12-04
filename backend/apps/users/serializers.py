"""User and authentication serializers with privilege-escalation and secret-logging guards."""

import logging

from django.contrib.auth import authenticate
from rest_framework import serializers

from apps.core.serializers import TenantModelSerializer
from .models import User
from .services.totp_service import TOTPService

logger = logging.getLogger(__name__)


class LoginSerializer(serializers.Serializer):
    """Validates email/password login credentials without logging plaintext secrets."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, data):
        email = data.get("email")
        logger.info("Authentication attempt for email=%s", email)
        user = authenticate(email=email, password=data.get("password"))
        if user and user.is_active:
            return {"user": user}
        raise serializers.ValidationError("Incorrect Credentials")


class MFALoginSerializer(serializers.Serializer):
    """Validates email, password, and 6-digit RFC 6238 TOTP code."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    totpCode = serializers.CharField(write_only=True, min_length=6, max_length=6)

    def validate(self, data):
        email = data.get("email")
        user = authenticate(email=email, password=data.get("password"))
        if not user or not user.is_active:
            raise serializers.ValidationError("Incorrect Credentials")
        if not user.totp_enabled or not TOTPService.verify_code(
            user.totp_secret, data.get("totpCode", ""), user_id=str(user.id)
        ):
            raise serializers.ValidationError("Invalid or expired MFA code.")
        return {"user": user}


class TOTPCodeSerializer(serializers.Serializer):
    """Validates a 6-digit TOTP verification code for enrollment or disablement."""

    code = serializers.CharField(min_length=6, max_length=6)


class UserSerializer(TenantModelSerializer):
    """Tenant-aware User serializer preventing role self-promotion and secret exposure."""

    password = serializers.CharField(write_only=True, required=False, allow_blank=False)

    class Meta:
        model = User
        exclude = (
            "is_superuser",
            "is_staff",
            "groups",
            "user_permissions",
            "last_login",
            "totp_secret",
        )
        read_only_fields = ("totp_enabled",)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context.get("request")
        actor = getattr(request, "user", None) if request else None
        if not actor or not actor.is_authenticated:
            return attrs

        is_global = getattr(actor, "role", "") == "GLOBAL_ADMIN" or getattr(
            actor, "is_superuser", False
        )
        requested_role = attrs.get("role")
        if not is_global:
            if requested_role == User.Role.GLOBAL_ADMIN:
                raise serializers.ValidationError(
                    {"role": "Only a Global Admin may assign the GLOBAL_ADMIN role."}
                )
            if getattr(actor, "role", "") != User.Role.COMPANY_ADMIN:
                for privileged in ("role", "permissions", "organization_id"):
                    attrs.pop(privileged, None)
        return attrs
