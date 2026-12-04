"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from apps.users.views import UserViewSet
from apps.core.views import OrganizationViewSet, api_endpoints_view, health_live_view, health_ready_view
from apps.systems.views import (
    IdentityLifecycleWebhookView,
    IdentityWebhookSimulateView,
    JiraRemediationWebhookView,
    SlackInteractionsView,
    SlackWebhookView,
    SystemAccountViewSet,
    SystemViewSet,
    TeamsWebhookView,
)
from apps.reviews.views import (
    CampaignScheduleViewSet,
    CampaignViewSet,
    RecommendationViewSet,
    DeprovisioningExecutionViewSet,
    DiscoveredSystemViewSet,
    GlobalPolicyViewSet,
    LifecycleActionViewSet,
    AIAnalystViewSet,
)
from apps.audit.views import AuditLogViewSet, DriftAlertViewSet, WebhookViewSet
from apps.users.views.feature_flags import FeatureFlagViewSet
from apps.systems.views.verification import ExtractionVerificationViewSet
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

router = DefaultRouter()
router.register(r'users', UserViewSet, basename='user')
router.register(r'systems', SystemViewSet, basename='system')
router.register(r'accounts', SystemAccountViewSet, basename='account')
router.register(r'campaigns', CampaignViewSet, basename='campaign')
router.register(r'campaign-schedules', CampaignScheduleViewSet, basename='campaign-schedule')
router.register(r'recommendations', RecommendationViewSet, basename='recommendation')
router.register(r'deprovisioning', DeprovisioningExecutionViewSet, basename='deprovisioning')
router.register(r'lifecycle-actions', LifecycleActionViewSet, basename='lifecycle-action')
router.register(r'discovered-systems', DiscoveredSystemViewSet, basename='discovered-system')
router.register(r'policies', GlobalPolicyViewSet, basename='policy')
router.register(r'ask', AIAnalystViewSet, basename='ask')
router.register(r'auditlogs', AuditLogViewSet, basename='auditlog')
router.register(r'drift-alerts', DriftAlertViewSet, basename='drift-alert')
router.register(r'webhooks', WebhookViewSet, basename='webhook')
router.register(r'feature-flags', FeatureFlagViewSet, basename='feature-flag')
router.register(r'verifications', ExtractionVerificationViewSet, basename='verification')
router.register(r'organizations', OrganizationViewSet, basename='organization')

from apps.users.views.device_auth import DeviceAuthorizeView, DeviceTokenView, DeviceVerifyView
from apps.users.views.auth_cookies import CookieTokenRefreshView
from apps.users.views.oidc_views import AuthConfigView, OIDCAuthorizeView, OIDCCallbackView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/live/', health_live_view, name='health-live'),
    path('api/health/ready/', health_ready_view, name='health-ready'),
    path('api/auth/config/', AuthConfigView.as_view(), name='auth-config'),
    path('api/auth/oidc/authorize/', OIDCAuthorizeView.as_view(), name='oidc-authorize'),
    path('api/auth/oidc/callback/', OIDCCallbackView.as_view(), name='oidc-callback'),
    path('api/auth/device/authorize/', DeviceAuthorizeView.as_view(), name='device-authorize'),
    path('api/auth/device/token/', DeviceTokenView.as_view(), name='device-token'),
    path('api/auth/device/verify/', DeviceVerifyView.as_view(), name='device-verify'),
    path('api/endpoints/', api_endpoints_view, name='api-endpoints'),
    path('api/webhooks/slack/', SlackWebhookView.as_view(), name='slack_webhook'),
    path('api/webhooks/slack/interactions/', SlackInteractionsView.as_view(), name='slack_interactions'),
    path('api/webhooks/teams/', TeamsWebhookView.as_view(), name='teams_webhook'),
    path('api/webhooks/identity/<int:system_id>/', IdentityLifecycleWebhookView.as_view(), name='identity_webhook'),
    path('api/webhooks/identity/<int:system_id>/simulate/', IdentityWebhookSimulateView.as_view(), name='identity_webhook_simulate'),
    path('api/webhooks/jira/<int:system_id>/', JiraRemediationWebhookView.as_view(), name='jira_webhook'),
    path('api/', include(router.urls)),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    path('api/token/refresh/', CookieTokenRefreshView.as_view(), name='token_refresh'),
    path('api/users/token/refresh/', CookieTokenRefreshView.as_view(), name='users_token_refresh'),
]
