"""Read-only + analyst verification ViewSet for staged AI extractions."""

from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.mixins import TenantMixin
from apps.core.permissions import IsGovernanceUser, IsSecurityAnalyst
from ..models import ExtractionVerification
from ..serializers import ExtractionVerificationSerializer
from ..services.sync_service import SystemSyncService


class ExtractionVerificationViewSet(TenantMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only ViewSet allowing Security Analysts to approve or reject AI extractions."""

    queryset = ExtractionVerification.objects.select_related("sync_request__system").order_by(
        "-created_at"
    )
    serializer_class = ExtractionVerificationSerializer
    sync_service = SystemSyncService()

    def get_permissions(self):
        return [permissions.IsAuthenticated(), IsGovernanceUser()]

    def get_queryset(self):
        return super().get_queryset().filter(status=ExtractionVerification.Status.PENDING)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Human analyst approves the AI extraction (tenant-isolated via get_object)."""
        verification = self.get_object()
        try:
            self.sync_service.confirm_verification(verification.id, request.user)
            return Response({"status": "Extraction verified and committed."})
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """Human analyst rejects the AI extraction and notifies the Slack thread."""
        verification = self.get_object()
        verification.status = ExtractionVerification.Status.REJECTED
        verification.verified_by = request.user
        verification.save()

        try:
            self.sync_service.slack_service.send_message(
                channel=verification.sync_request.channel_id,
                text=(
                    "AUDIT ALERT: Submitted evidence was rejected by a Security Analyst. "
                    "Please re-upload high-quality evidence."
                ),
                thread_ts=verification.sync_request.thread_ts,
            )
        except Exception:
            pass
        return Response({"status": "Extraction rejected."})
