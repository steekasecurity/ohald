"""RFC 8628 CLI Device Authorization Grant views with row locking and rate-limiting."""

from datetime import timedelta
import secrets
import uuid

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.utils.rate_limit import rate_limit
from ..models import DeviceCode


@method_decorator(rate_limit(15, 60, key_prefix="device_authorize"), name="post")
class DeviceAuthorizeView(APIView):
    """Step 1: CLI requests authorization codes."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        device_code = str(uuid.uuid4())
        user_code = "".join(secrets.choice("BCDFGHJKLMNPQRSTVWXZ2456789") for _ in range(8))
        expires_at = timezone.now() + timedelta(minutes=10)
        DeviceCode.objects.create(
            device_code=device_code,
            user_code=user_code,
            expires_at=expires_at,
        )
        base_url = getattr(settings, "BASE_URL", "http://localhost:8000").rstrip("/")
        return Response(
            {
                "device_code": device_code,
                "user_code": user_code,
                "verification_uri": f"{base_url}/api/auth/device/verify/",
                "expires_in": 600,
                "interval": 5,
            }
        )


@method_decorator(rate_limit(30, 60, key_prefix="device_token"), name="post")
class DeviceTokenView(APIView):
    """Step 2: CLI polls for JWT token after user authorizes (atomic single-redemption)."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        device_code = request.data.get("device_code")
        if not device_code:
            return Response({"error": "invalid_request"}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            try:
                device = (
                    DeviceCode.objects.select_for_update()
                    .select_related("user")
                    .get(device_code=device_code)
                )
            except DeviceCode.DoesNotExist:
                return Response({"error": "invalid_grant"}, status=status.HTTP_400_BAD_REQUEST)

            if device.is_expired():
                device.delete()
                return Response({"error": "expired_token"}, status=status.HTTP_400_BAD_REQUEST)

            if not device.is_authorized:
                return Response(
                    {"error": "authorization_pending"}, status=status.HTTP_400_BAD_REQUEST
                )

            if not device.user or not device.user.is_active:
                device.delete()
                return Response({"error": "access_denied"}, status=status.HTTP_403_FORBIDDEN)

            refresh = RefreshToken.for_user(device.user)
            response_data = {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "token_type": "Bearer",
            }
            device.delete()
            return Response(response_data)


@method_decorator(rate_limit(10, 60, key_prefix="device_verify"), name="post")
class DeviceVerifyView(APIView):
    """Step 3: Authenticated active user enters user_code in browser to authorize CLI."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if not request.user.is_active:
            return Response({"error": "Inactive user"}, status=status.HTTP_403_FORBIDDEN)
        user_code = str(request.data.get("user_code") or "").strip().upper()
        with transaction.atomic():
            try:
                device = DeviceCode.objects.select_for_update().get(
                    user_code=user_code, is_authorized=False
                )
            except DeviceCode.DoesNotExist:
                return Response({"error": "Invalid code"}, status=status.HTTP_404_NOT_FOUND)

            if device.is_expired():
                return Response({"error": "Code expired"}, status=status.HTTP_400_BAD_REQUEST)

            device.is_authorized = True
            device.user = request.user
            device.save()
            return Response({"status": "Success. Your CLI is now authorized."})
