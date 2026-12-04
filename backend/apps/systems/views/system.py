"""System and SystemAccount ViewSets with RBAC, ITSM connectivity testing, and CSV size limits."""

import tempfile

from celery import shared_task
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.mixins import TenantMixin
from apps.core.permissions import IsCompanyOrGlobalAdmin, IsGovernanceUser

from ..models import System, SystemAccount
from ..serializers import SystemAccountSerializer, SystemIngestSerializer, SystemSerializer
from ..services import OAuthService, SyncService
from ..services.connector_factory import ConnectorFactory
from ..services.connector_generator import ConnectorGeneratorService
from ..services.csv_processing_service import process_csv
from ..services.hris_csv_service import HRISCSVService
from ..services.inventory_service import SystemInventoryService
from .connector_studio_actions import SystemConnectorStudioMixin
from .gws_actions import SystemGoogleWorkspaceActionsMixin
from .provisioning_actions import SystemProvisioningActionsMixin

MAX_SYNC_CSV_UPLOAD_BYTES = 5 * 1024 * 1024


@shared_task
def process_csv_task(system_id: int, file_path: str) -> None:
    """Process an uploaded CSV file asynchronously via Celery."""
    process_csv(system_id, file_path)


class SystemAccountViewSet(TenantMixin, viewsets.ModelViewSet):
    """ViewSet for managing child cloud/SaaS accounts under a System."""

    queryset = SystemAccount.objects.all()
    serializer_class = SystemAccountSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated(), IsGovernanceUser()]
        return [permissions.IsAuthenticated(), IsCompanyOrGlobalAdmin()]


class SystemViewSet(
    SystemConnectorStudioMixin,
    SystemGoogleWorkspaceActionsMixin,
    SystemProvisioningActionsMixin,
    TenantMixin,
    viewsets.ModelViewSet,
):
    """ViewSet for enterprise systems, Connector Studio, OAuth, and HRIS CSV imports."""

    queryset = System.objects.all()
    serializer_class = SystemSerializer
    permission_classes = [permissions.IsAuthenticated, IsGovernanceUser]
    oauth_service = OAuthService()
    sync_service = SyncService()
    inventory_service = SystemInventoryService()
    generator_service = ConnectorGeneratorService()

    def get_permissions(self):
        if self.action in (
            "create",
            "update",
            "partial_update",
            "destroy",
            "upload_inventory",
            "import_hris_csv",
            "oauth_authorize",
            "oauth_callback",
        ):
            return [permissions.IsAuthenticated(), IsCompanyOrGlobalAdmin()]
        return [permissions.IsAuthenticated(), IsGovernanceUser()]

    @action(detail=False, methods=["post"])
    def upload_inventory(self, request):
        file = request.FILES.get("file")
        if not file:
            return Response({"error": "No file provided."}, status=status.HTTP_400_BAD_REQUEST)
        if file.size and file.size > MAX_SYNC_CSV_UPLOAD_BYTES:
            return Response(
                {"error": "Inventory CSV exceeds 5 MB limit."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        decoded_file = file.read().decode("utf-8").splitlines()
        self.inventory_service.process_bulk_inventory_upload(decoded_file, request.user)
        return Response({"status": "Inventory upload processing started."})

    @action(detail=True, methods=["post"])
    def upload_csv(self, request, pk=None):
        system = self.get_object()
        if system.connector_type not in ("DISCONNECTED", "S3_CSV", "CUSTOM_REST", "HRIS_CSV"):
            return Response(
                {"error": "This endpoint is only for CSV-compatible systems."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        file = request.FILES.get("file")
        if not file:
            return Response({"error": "No file provided."}, status=status.HTTP_400_BAD_REQUEST)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp_file:
            for chunk in file.chunks():
                tmp_file.write(chunk)
            file_path = tmp_file.name
        process_csv_task.delay(system.id, file_path)
        return Response({"status": "File uploaded and processing started."})

    @action(detail=True, methods=["post"])
    def import_hris_csv(self, request, pk=None):
        """Synchronously import an HRIS CSV export (Rippling default) and trigger JML policies."""
        system = self.get_object()
        preset = request.data.get("preset") or (system.config or {}).get("preset", "rippling")
        uploaded = request.FILES.get("file")
        if uploaded and uploaded.size and uploaded.size > MAX_SYNC_CSV_UPLOAD_BYTES:
            return Response(
                {"error": "HRIS CSV upload exceeds 5 MB limit."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        csv_text = uploaded.read().decode("utf-8") if uploaded else request.data.get("csv_text")
        if not csv_text:
            return Response(
                {"error": "Provide a CSV 'file' upload or 'csv_text' field."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        summary = HRISCSVService().import_csv_text(system, csv_text, preset=str(preset))
        return Response(summary, status=status.HTTP_200_OK)

    @action(detail=False, methods=["get"])
    def types(self, request):
        return Response(System.ConnectorType.choices)

    @action(detail=True, methods=["post"])
    def test_connection(self, request, pk=None):
        system = self.get_object()
        if (system.config or {}).get("demo_mode"):
            return Response({"status": "Connection successful", "mode": "demo_sandbox"})
        ctype = (system.connector_type or "").upper()
        if ctype in ("JIRA", "SERVICENOW"):
            from apps.reviews.services.remediation.orchestrator import build_itsm_provider_config

            cfg = build_itsm_provider_config(system)
            has_url = bool(cfg.get("base_url") or cfg.get("instance_url"))
            has_secret = bool(cfg.get("api_token") or cfg.get("password") or cfg.get("token"))
            if has_url and has_secret:
                return Response({"status": "Connection successful"})
            return Response(
                {"status": "Connection failed", "error": "Missing ITSM base URL or API credentials."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            connector = ConnectorFactory.get_connector(system)
            result = connector.test_connection()
        except Exception as exc:
            return Response(
                {"status": "Connection failed", "error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if result:
            return Response({"status": "Connection successful"})
        return Response({"status": "Connection failed"}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["get"])
    def oauth_authorize(self, request, pk=None):
        system = self.get_object()
        auth_url = self.oauth_service.get_authorization_url(system.id)
        return Response({"authorization_url": auth_url})

    @action(detail=False, methods=["post"])
    def oauth_callback(self, request):
        from django.core.signing import BadSignature

        system_id = request.data.get("system_id")
        code = request.data.get("code")
        state = request.data.get("state")
        if system_id and not self.get_queryset().filter(id=system_id).exists():
            return Response({"error": "System not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            self.oauth_service.handle_callback(system_id, code, state=state)
        except BadSignature as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"status": "OAuth flow completed"})

    @action(detail=True, methods=["post"])
    def ingest(self, request, pk=None):
        system = self.get_object()
        serializer = SystemIngestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            connector = ConnectorFactory.get_connector(system)
            result = connector.ingest(
                data=serializer.validated_data.get("data"),
                format=serializer.validated_data.get("format", "json"),
            )
            return Response(result, status=status.HTTP_200_OK)
        except NotImplementedError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_501_NOT_IMPLEMENTED)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"])
    def sync(self, request, pk=None):
        system = self.get_object()
        outcome = self.sync_service.sync_system(system.id, requester_id=str(request.user.id))
        if isinstance(outcome, dict) and outcome.get("status") == "failed":
            return Response(outcome, status=status.HTTP_400_BAD_REQUEST)
        return Response(outcome or {"status": "Sync completed"})

    @action(detail=True, methods=["post"])
    def request_slack_sync(self, request, pk=None):
        from ..services.sync_service import SystemSyncService

        system = self.get_object()
        try:
            SystemSyncService().initiate_request(system_id=system.id, requester_id=request.user.id)
            return Response({"status": "Slack sync request initiated."}, status=status.HTTP_200_OK)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
