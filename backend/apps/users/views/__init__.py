"""User management, TOTP MFA, and JWT authentication ViewSet with RBAC and HttpOnly cookies."""

from django.conf import settings
from django.utils.decorators import method_decorator
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.mixins import TenantMixin
from apps.core.permissions import IsCompanyOrGlobalAdmin
from apps.core.utils.rate_limit import rate_limit
from ..models import User
from ..serializers import LoginSerializer, MFALoginSerializer, TOTPCodeSerializer, UserSerializer
from ..services import UserService
from ..services.totp_service import TOTPService
from .auth_cookies import REFRESH_COOKIE_NAME, attach_refresh_cookie, clear_refresh_cookie


class UserViewSet(TenantMixin, viewsets.ModelViewSet):
    """Tenant-isolated ViewSet for User directory reads, admin mutations, login, MFA, and logout."""

    queryset = User.objects.all()
    serializer_class = UserSerializer
    user_service = UserService()

    def get_permissions(self):
        if self.action in ("login", "login_mfa"):
            return [permissions.AllowAny()]
        if self.action in ("create", "update", "partial_update", "destroy", "reset_mfa"):
            return [permissions.IsAuthenticated(), IsCompanyOrGlobalAdmin()]
        return [permissions.IsAuthenticated()]

    def list(self, request):
        queryset = self.get_queryset()
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def retrieve(self, request, pk=None):
        user = self.get_object()
        return Response(self.get_serializer(user).data)

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = self.user_service.create_user(**serializer.validated_data)
        return Response(self.get_serializer(user).data, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        updated = self.user_service.update_user(target, **serializer.validated_data)
        return Response(self.get_serializer(updated).data)

    def destroy(self, request, pk=None):
        target = self.get_object()
        self.user_service.delete_user(target)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @method_decorator(rate_limit(15, 60, key_prefix="auth_login"))
    @action(
        detail=False,
        methods=["post"],
        serializer_class=LoginSerializer,
        permission_classes=[permissions.AllowAny],
    )
    def login(self, request):
        if not getattr(settings, "AUTH_PASSWORD_LOGIN_ENABLED", True):
            return Response(
                {"error": "Password login is disabled. Please sign in with Single Sign-On (OIDC)."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        if user.totp_enabled:
            return Response(
                {
                    "success": True,
                    "data": {
                        "token": None,
                        "requiresMFA": True,
                    },
                    "message": "MFA verification required.",
                }
            )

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
                "message": "Login successful.",
            }
        )
        return attach_refresh_cookie(resp, str(refresh))

    @method_decorator(rate_limit(10, 60, key_prefix="auth_login_mfa"))
    @action(
        detail=False,
        methods=["post"],
        serializer_class=MFALoginSerializer,
        permission_classes=[permissions.AllowAny],
    )
    def login_mfa(self, request):
        if not getattr(settings, "AUTH_PASSWORD_LOGIN_ENABLED", True):
            return Response(
                {"error": "Password login is disabled. Please sign in with Single Sign-On (OIDC)."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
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
                "message": "MFA login successful.",
            }
        )
        return attach_refresh_cookie(resp, str(refresh))

    @action(detail=False, methods=["post"], url_path="totp/setup")
    def totp_setup(self, request):
        try:
            current_code = request.data.get("currentCode") or request.data.get("code")
            data = TOTPService.initiate_setup(request.user, current_code=current_code)
            return Response({"success": True, "data": data})
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)

    @method_decorator(rate_limit(5, 60, key_prefix="totp_verify"))
    @action(detail=False, methods=["post"], url_path="totp/verify", serializer_class=TOTPCodeSerializer)
    def totp_verify(self, request):
        serializer = TOTPCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not TOTPService.confirm_setup(request.user, serializer.validated_data["code"]):
            return Response({"error": "Invalid verification code."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"success": True, "data": {"totp_enabled": True}})

    @method_decorator(rate_limit(5, 60, key_prefix="totp_disable"))
    @action(detail=False, methods=["post"], url_path="totp/disable", serializer_class=TOTPCodeSerializer)
    def totp_disable(self, request):
        serializer = TOTPCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not TOTPService.disable_totp(request.user, serializer.validated_data["code"]):
            return Response({"error": "Invalid verification code."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"success": True, "data": {"totp_enabled": False}})

    @action(detail=False, methods=["get", "patch"], permission_classes=[permissions.IsAuthenticated])
    def me(self, request):
        user = request.user
        if request.method == "PATCH":
            for field in ("name", "department", "title", "slack_id"):
                if field in request.data:
                    val = request.data.get(field)
                    setattr(user, field, (str(val).strip() or None) if field != "name" else str(val).strip())
            if request.data.get("new_password"):
                if not user.check_password(str(request.data.get("current_password") or "")):
                    return Response(
                        {"error": "Current password is incorrect."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                user.set_password(str(request.data["new_password"]))
            user.save()
        return Response({"success": True, "data": self.get_serializer(user).data})

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[permissions.IsAuthenticated, IsCompanyOrGlobalAdmin],
    )
    def reset_mfa(self, request, pk=None):
        from django.contrib.contenttypes.models import ContentType

        from apps.audit.models import AuditLog

        target = self.get_object()
        target.totp_enabled = False
        target.totp_secret = None
        target.save(update_fields=["totp_enabled", "totp_secret"])
        AuditLog.all_objects.create(
            organization_id=target.organization_id,
            event_type="user.mfa_reset_by_admin",
            actor=request.user,
            content_type=ContentType.objects.get_for_model(User),
            object_id=str(target.id),
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={"target_email": target.email},
        )
        return Response({"status": "MFA reset completed.", "totp_enabled": False})

    @action(detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def logout(self, request):
        refresh_str = request.data.get("refresh") or request.COOKIES.get(REFRESH_COOKIE_NAME)
        if refresh_str:
            try:
                RefreshToken(refresh_str).blacklist()
            except TokenError:
                if request.data.get("refresh"):
                    return Response(
                        {"error": "Invalid or expired refresh token."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
        resp = Response(status=status.HTTP_204_NO_CONTENT)
        return clear_refresh_cookie(resp)
