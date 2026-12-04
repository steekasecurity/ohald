"""Public appliance auth configuration and OpenID Connect (OIDC) SSO endpoints."""

from django.utils.decorators import method_decorator
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.utils.rate_limit import rate_limit
from apps.users.serializers import UserSerializer
from apps.users.services.oidc_service import OIDCAuthenticationError, OIDCService
from .auth_cookies import attach_refresh_cookie


class OIDCCallbackSerializer(serializers.Serializer):
    """Input validation for OIDC authorization-code exchange."""

    code = serializers.CharField()
    state = serializers.CharField()
    redirect_uri = serializers.URLField()


class AuthConfigView(APIView):
    """Public endpoint returning active appliance login methods (Password, TOTP, OIDC)."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({"success": True, "data": OIDCService.get_public_auth_config()})


class OIDCAuthorizeView(APIView):
    """Generate signed OIDC authorization redirect URL for the configured IdP."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    @method_decorator(rate_limit(20, 60, key_prefix="oidc_authorize"))
    def get(self, request):
        redirect_uri = request.query_params.get("redirect_uri") or ""
        if not redirect_uri:
            return Response(
                {"error": "redirect_uri query parameter is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            auth_url = OIDCService().build_authorization_url(redirect_uri=redirect_uri)
        except OIDCAuthenticationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"success": True, "data": {"authorization_url": auth_url}})


class OIDCCallbackView(APIView):
    """Verify OIDC callback state/code and issue session JWT + HttpOnly refresh cookie."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    @method_decorator(rate_limit(15, 60, key_prefix="oidc_callback"))
    def post(self, request):
        serializer = OIDCCallbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = OIDCService().authenticate_callback(
                code=serializer.validated_data["code"],
                state=serializer.validated_data["state"],
                redirect_uri=serializer.validated_data["redirect_uri"],
            )
        except OIDCAuthenticationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        refresh = RefreshToken.for_user(user)
        resp = Response(
            {
                "success": True,
                "data": {
                    "token": str(refresh.access_token),
                    "refresh": str(refresh),
                    "user": UserSerializer(user, context={"request": request}).data,
                    "featureFlags": {"enableMFA": True},
                    "requiresMFA": False,
                },
                "message": "OIDC SSO login successful.",
            }
        )
        return attach_refresh_cookie(resp, str(refresh))
