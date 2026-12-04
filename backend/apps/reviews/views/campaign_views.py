"""Campaign and CampaignSchedule ViewSets (re-exports RecommendationViewSet)."""

from django.http import HttpResponse
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.audit.services import NotificationService
from apps.core.mixins import TenantMixin
from apps.core.permissions import IsCompanyOrGlobalAdmin, IsGovernanceUser

from ..models import Campaign, CampaignSchedule, Recommendation
from ..serializers import CampaignScheduleSerializer, CampaignSerializer
from ..services import ReviewService
from ..services.deprovisioning.service import DeprovisioningService
from .recommendation_views import RecommendationViewSet


class CampaignViewSet(TenantMixin, viewsets.ModelViewSet):
    """ViewSet for access review campaigns, completion, and SOC2 evidence exports."""

    queryset = Campaign.objects.all().order_by("-created_at")
    serializer_class = CampaignSerializer
    permission_classes = [permissions.IsAuthenticated, IsGovernanceUser]
    review_service = ReviewService()

    def get_permissions(self):
        if self.action == "destroy":
            return [permissions.IsAuthenticated(), IsCompanyOrGlobalAdmin()]
        return [permissions.IsAuthenticated(), IsGovernanceUser()]

    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        from ..services.report_service import ReportService

        campaign = self.get_object()
        try:
            data = ReportService().get_campaign_report_data(campaign.id)
            return Response(data)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=True, methods=["get"])
    def download_evidence_pack(self, request, pk=None):
        from ..services.report_service import ReportService

        campaign = self.get_object()
        try:
            zip_bytes = ReportService().generate_audit_evidence_pack(campaign.id)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        response = HttpResponse(zip_bytes, content_type="application/zip")
        response["Content-Disposition"] = (
            f'attachment; filename="Audit_Evidence_Pack_Campaign_{campaign.id}.zip"'
        )
        return response

    @action(detail=True, methods=["post"])
    def approve_all(self, request, pk=None):
        campaign = self.get_object()
        self.review_service.approve_all(campaign)
        return Response({"status": "All eligible non-privileged recommendations approved"})

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        campaign = self.get_object()
        head_log = (
            AuditLog.all_objects.filter(organization_id=campaign.organization_id)
            .order_by("-timestamp")
            .first()
        )
        metrics = dict(campaign.metrics or {})
        metrics["completed_at"] = timezone.now().isoformat()
        if head_log and getattr(head_log, "entry_hash", None):
            metrics["certification_entry_hash"] = head_log.entry_hash
        campaign.status = Campaign.CampaignStatus.COMPLETED
        campaign.metrics = metrics
        campaign.save(update_fields=["status", "metrics", "updated_at"])

        deprov_service = DeprovisioningService()
        pending_revokes = Recommendation.objects.filter(
            campaign=campaign,
            ai_action="REVOKE",
            status__in=["PENDING", "APPROVED_AI"],
        )
        for rec in pending_revokes:
            deprov_service.queue_deprovisioning(rec.id)

        from apps.core.models import Organization
        from apps.systems.services.slack_bot_service import SlackBotService

        org_config = Organization.objects.filter(id=campaign.organization_id).first()
        channel_id = org_config.slack_notification_channel if org_config else None
        if channel_id:
            try:
                SlackBotService().report_campaign_completion(campaign.id, channel_id)
            except Exception:
                pass

        from ..services.remediation.orchestrator import RemediationOrchestrator

        RemediationOrchestrator().remediate_campaign(campaign.id)
        NotificationService().dispatch_event(
            campaign.organization_id,
            "campaign.completed",
            {
                "campaign_id": campaign.id,
                "campaign_name": campaign.name,
                "review_scope": campaign.review_scope,
                "total_users": campaign.total_users,
            },
        )
        return Response(CampaignSerializer(campaign, context={"request": request}).data)

    @action(detail=False, methods=["post"])
    def start(self, request):
        name = request.data.get("name")
        system_ids = request.data.get("system_ids", [])
        review_scope = request.data.get("review_scope") or Campaign.ReviewScope.ALL_ACCESS
        if not name or not system_ids:
            return Response(
                {"error": "Name and system_ids are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            campaign = self.review_service.start_review(
                name, system_ids, request.user, review_scope=str(review_scope)
            )
            return Response(
                CampaignSerializer(campaign, context={"request": request}).data,
                status=status.HTTP_201_CREATED,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            return Response(
                {"error": "Failed to start access review campaign."},
                status=status.HTTP_400_BAD_REQUEST,
            )


class CampaignScheduleViewSet(TenantMixin, viewsets.ModelViewSet):
    """ViewSet for automated recurring review campaign schedules."""

    queryset = CampaignSchedule.objects.prefetch_related("target_systems").order_by("-created_at")
    serializer_class = CampaignScheduleSerializer
    permission_classes = [permissions.IsAuthenticated, IsGovernanceUser]


__all__ = ["CampaignViewSet", "CampaignScheduleViewSet", "RecommendationViewSet"]
