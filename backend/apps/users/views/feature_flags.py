from rest_framework import permissions, viewsets
from rest_framework.response import Response


DEFAULT_APPLIANCE_FLAGS = {
    "enableMFA": True,
    "enablePasskeys": False,
    "enableWebhooks": True,
    "enableCSVExport": True,
    "enableRealTimeAlerts": True,
    "enableBulkOperations": True,
    "enableAdvancedReporting": True,
    "enableAuditLog": True,
    "enableSystemConnectors": True,
    "enableNewUI": True,
    "conversational_access_bot": "experimental",
    "secure_connector_generation": "experimental",
}


class FeatureFlagViewSet(viewsets.ViewSet):
    """Returns typed appliance feature flags for the authenticated user."""

    permission_classes = [permissions.IsAuthenticated]

    def list(self, request):
        return Response({"success": True, "data": dict(DEFAULT_APPLIANCE_FLAGS)})
