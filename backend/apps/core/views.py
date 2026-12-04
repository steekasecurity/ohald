from urllib.parse import unquote

from django.conf import settings
from django.db import connections
from django.urls import NoReverseMatch, reverse
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status, viewsets, permissions
from .models import Organization
from .serializers import OrganizationSerializer


def check_database_connection() -> bool:
    """Verify default database connectivity."""
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
        return True
    except Exception:
        return False


def check_redis_connection() -> bool:
    """Verify Redis broker connectivity when configured."""
    broker_url = getattr(settings, "CELERY_BROKER_URL", "")
    if not broker_url or not broker_url.startswith(("redis://", "rediss://")):
        return True
    try:
        import redis

        client = redis.from_url(broker_url, socket_connect_timeout=2, socket_timeout=2)
        return bool(client.ping())
    except Exception:
        return False


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health_live_view(request):
    """Lightweight liveness probe for container orchestrators."""
    return Response({"status": "alive"}, status=status.HTTP_200_OK)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health_ready_view(request):
    """Readiness probe verifying database and Redis connectivity."""
    db_ok = check_database_connection()
    redis_ok = check_redis_connection()
    checks = {
        "database": "ok" if db_ok else "error",
        "redis": "ok" if redis_ok else "error",
    }
    if db_ok and redis_ok:
        return Response({"status": "ready", "checks": checks}, status=status.HTTP_200_OK)
    return Response(
        {"status": "degraded", "checks": checks},
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )

from .permissions import IsCompanyOrGlobalAdmin, IsGlobalAdmin


class OrganizationViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Organization settings with strict tenant and admin RBAC.
    """
    queryset = Organization.objects.all()
    serializer_class = OrganizationSerializer

    def get_permissions(self):
        if self.action in ("create", "destroy"):
            return [permissions.IsAuthenticated(), IsGlobalAdmin()]
        if self.action in ("update", "partial_update"):
            return [permissions.IsAuthenticated(), IsCompanyOrGlobalAdmin()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "role", "") == "GLOBAL_ADMIN":
            return Organization.objects.all()
        if not getattr(user, "organization_id", None):
            return Organization.objects.none()
        return Organization.objects.filter(id=user.organization_id)

@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def api_endpoints_view(request, format=None):
    """
    An endpoint for the frontend to discover all API URLs.
    This helps to decouple the frontend from hardcoded URL paths.
    """
    api_urls = {}

    # The key is the logical name the frontend will use.
    # The value is a tuple of (django_url_name, needs_pk_placeholder).
    endpoint_definitions = {
        # users & appliance auth
        'login': ('user-login', False),
        'login_mfa': ('user-login-mfa', False),
        'totp_setup': ('user-totp-setup', False),
        'totp_verify': ('user-totp-verify', False),
        'totp_disable': ('user-totp-disable', False),
        'auth_config': ('auth-config', False),
        'oidc_authorize': ('oidc-authorize', False),
        'oidc_callback': ('oidc-callback', False),
        'me': ('user-me', False),
        'logout': ('user-logout', False),
        'users': ('user-list', False),
        'user': ('user-detail', True),
        # systems
        'systems': ('system-list', False),
        'system': ('system-detail', True),
        # reviews
        'campaigns': ('campaign-list', False),
        'campaign': ('campaign-detail', True),
        'recommendations': ('recommendation-list', False),
        'recommendation': ('recommendation-detail', True),
        # audit
        'auditlogs': ('auditlog-list', False),
        'auditlog': ('auditlog-detail', True),
        'webhooks': ('webhook-list', False),
        'webhook': ('webhook-detail', True),
        # organizations & feature flags
        'organizations': ('organization-list', False),
        'organization': ('organization-detail', True),
        'feature-flags': ('feature-flag-list', False),
        # verifications
        'verifications': ('verification-list', False),
        'verification': ('verification-detail', True),
        # other
        'token_refresh': ('token_refresh', False),
    }

    for name, (url_name, needs_pk) in endpoint_definitions.items():
        try:
            if needs_pk:
                api_urls[name] = unquote(reverse(url_name, args=['{pk}']))
            else:
                api_urls[name] = reverse(url_name)
        except NoReverseMatch:
            pass
            
    return Response({'success': True, 'data': api_urls})