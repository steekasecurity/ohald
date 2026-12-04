"""Standard-library RFC 6238 TOTP Multi-Factor Authentication service."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from typing import Dict, Optional
from urllib.parse import quote

from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.db import transaction

from apps.audit.models import AuditLog
from apps.users.models import User


class TOTPService:
    """Generates and verifies RFC 6238 6-digit TOTP codes without external dependencies."""

    STEP_SECONDS = 30
    DIGITS = 6
    PENDING_TTL_SECONDS = 600

    @staticmethod
    def generate_secret() -> str:
        """Generate a cryptographic 160-bit Base32 TOTP secret."""
        raw = secrets.token_bytes(20)
        return base64.b32encode(raw).decode("ascii").rstrip("=")

    @classmethod
    def _hotp(cls, secret: str, counter: int) -> str:
        padded = secret.strip().upper().replace(" ", "")
        missing_padding = len(padded) % 8
        if missing_padding:
            padded += "=" * (8 - missing_padding)
        key = base64.b32decode(padded, casefold=True)
        msg = struct.pack(">Q", counter)
        digest = hmac.new(key, msg, hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
        return str(binary % (10**cls.DIGITS)).zfill(cls.DIGITS)

    @classmethod
    def generate_code(cls, secret: str, for_time: Optional[int] = None) -> str:
        """Compute the current 6-digit TOTP code for `secret`."""
        ts = int(for_time if for_time is not None else time.time())
        return cls._hotp(secret, ts // cls.STEP_SECONDS)

    @classmethod
    def verify_code(
        cls,
        secret: Optional[str],
        code: str,
        user_id: Optional[str] = None,
        window: int = 1,
        purpose: str = "login",
    ) -> bool:
        """Verify a 6-digit TOTP code with ±`window` step tolerance and atomic replay guard."""
        if not secret or not code:
            return False
        normalized = str(code).strip()
        if len(normalized) != cls.DIGITS or not normalized.isdigit():
            return False

        current_counter = int(time.time()) // cls.STEP_SECONDS
        for delta in range(-window, window + 1):
            counter = current_counter + delta
            expected = cls._hotp(secret, counter)
            if hmac.compare_digest(expected, normalized):
                if user_id:
                    replay_key = f"totp_used:{purpose}:{user_id}:{counter}"
                    if not cache.add(replay_key, True, timeout=cls.STEP_SECONDS * (window * 2 + 2)):
                        return False
                return True
        return False

    @classmethod
    def build_otpauth_uri(cls, email: str, secret: str, issuer: str = "Ohlad") -> str:
        """Build standard `otpauth://totp/` provisioning URI for authenticator apps."""
        label = quote(f"{issuer}:{email}")
        return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"

    @classmethod
    @transaction.atomic
    def initiate_setup(cls, user: User, current_code: Optional[str] = None) -> Dict[str, str]:
        """Provision a pending TOTP secret without disabling already-active MFA."""
        if user.totp_enabled:
            if not current_code or not cls.verify_code(
                user.totp_secret, current_code, user_id=str(user.id), purpose="reenroll"
            ):
                raise PermissionError("Current TOTP code is required to rotate active MFA.")
        secret = cls.generate_secret()
        cache.set(f"totp_pending:{user.id}", secret, timeout=cls.PENDING_TTL_SECONDS)
        if not user.totp_enabled:
            user.totp_secret = secret
            user.save(update_fields=["totp_secret"])
        uri = cls.build_otpauth_uri(user.email, secret)
        return {"secret": secret, "otpauthUri": uri}

    @classmethod
    @transaction.atomic
    def confirm_setup(cls, user: User, code: str) -> bool:
        """Verify 6-digit code and mark `user.totp_enabled = True` with audit attribution."""
        pending_secret = cache.get(f"totp_pending:{user.id}") or user.totp_secret
        if not cls.verify_code(pending_secret, code, user_id=str(user.id), purpose="enroll"):
            return False
        user.totp_secret = pending_secret
        user.totp_enabled = True
        user.save(update_fields=["totp_secret", "totp_enabled"])
        cache.delete(f"totp_pending:{user.id}")
        AuditLog.all_objects.create(
            event_type="user.mfa_enabled",
            actor=user,
            content_type=ContentType.objects.get_for_model(User),
            object_id=str(user.id),
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={"method": "totp", "email": user.email},
            organization_id=user.organization_id,
        )
        return True

    @classmethod
    @transaction.atomic
    def disable_totp(cls, user: User, code: str) -> bool:
        """Verify active TOTP code before disabling MFA and wiping `totp_secret`."""
        if not user.totp_enabled or not cls.verify_code(
            user.totp_secret, code, user_id=str(user.id), purpose="disable"
        ):
            return False
        user.totp_enabled = False
        user.totp_secret = None
        user.save(update_fields=["totp_enabled", "totp_secret"])
        cache.delete(f"totp_pending:{user.id}")
        AuditLog.all_objects.create(
            event_type="user.mfa_disabled",
            actor=user,
            content_type=ContentType.objects.get_for_model(User),
            object_id=str(user.id),
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={"method": "totp", "email": user.email},
            organization_id=user.organization_id,
        )
        return True
