"""Recommendation ViewSet with RBAC, self-review SoD, and AuditLog attribution."""

from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.core.mixins import TenantMixin
from apps.core.utils.parsing import parse_bool

from ..models import Recommendation
from ..serializers import RecommendationSerializer
from ..services import ReviewService
from ..services.deprovisioning.service import DeprovisioningService
from ..services.review_service import is_self_target_recommendation


class RecommendationViewSet(TenantMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only + SoD-gated action ViewSet for access review recommendations."""

    queryset = Recommendation.objects.select_related("user", "reviewer", "system").order_by(
        "-created_at"
    )
    serializer_class = RecommendationSerializer
    permission_classes = [permissions.IsAuthenticated]
    review_service = ReviewService()

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not getattr(user, "is_superuser", False) and getattr(user, "role", "") == "EMPLOYEE":
            qs = qs.filter(reviewer=user)

        params = self.request.query_params
        if params.get("campaign"):
            qs = qs.filter(campaign_id=params["campaign"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("ai_action"):
            qs = qs.filter(ai_action=params["ai_action"])
        if params.get("user_email"):
            qs = qs.filter(user_email__iexact=params["user_email"])
        if params.get("system"):
            qs = qs.filter(system_id=params["system"])
        if "is_privileged" in params:
            qs = qs.filter(is_privileged=parse_bool(params.get("is_privileged")))
        return qs

    def _authorize_reviewer_action(self, request, rec: Recommendation) -> None:
        if is_self_target_recommendation(rec, request.user):
            raise PermissionError("Separation of Duties: You cannot triage your own access.")
        role = getattr(request.user, "role", "")
        is_gov = getattr(request.user, "is_superuser", False) or role in (
            "GLOBAL_ADMIN",
            "COMPANY_ADMIN",
            "ANALYST",
        )
        if not is_gov and rec.reviewer_id != request.user.id:
            raise PermissionError("You are not authorized to modify this recommendation.")

    def _audit(
        self, request, rec: Recommendation, event_type: str, meta: dict | None = None
    ) -> None:
        AuditLog.all_objects.create(
            organization_id=rec.organization_id,
            event_type=event_type,
            actor=request.user,
            content_type=ContentType.objects.get_for_model(Recommendation),
            object_id=str(rec.id),
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={
                "user_email": rec.user_email,
                "access_level": rec.access_level,
                **(meta or {}),
            },
        )

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        rec = self.get_object()
        try:
            updated = self.review_service.approve_recommendation(
                rec.id, request.user, expires_at=request.data.get("expires_at")
            )
            self._audit(
                request,
                updated,
                "recommendation.approved",
                {"expires_at": str(updated.expires_at or "")},
            )
            return Response(self.get_serializer(updated).data)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        rec = self.get_object()
        try:
            self._authorize_reviewer_action(request, rec)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        rec.status = Recommendation.RecommendationStatus.REJECTED
        rec.reviewer = request.user
        rec.reviewed_at = timezone.now()
        rec.save(update_fields=["status", "reviewer", "reviewed_at", "updated_at"])
        self._audit(request, rec, "recommendation.rejected")
        return Response(self.get_serializer(rec).data)

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        rec = self.get_object()
        try:
            self._authorize_reviewer_action(request, rec)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        if rec.ai_action != Recommendation.AIAction.REVOKE:
            rec.ai_action = Recommendation.AIAction.REVOKE
            rec.save(update_fields=["ai_action", "updated_at"])
        DeprovisioningService().queue_deprovisioning(rec.id)
        rec.refresh_from_db()
        self._audit(request, rec, "recommendation.queued_revoke")
        return Response(self.get_serializer(rec).data)

    @action(detail=True, methods=["post"])
    def downgrade(self, request, pk=None):
        rec = self.get_object()
        try:
            self._authorize_reviewer_action(request, rec)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        target_role = str(request.data.get("target_role") or "member").strip()
        evidence = dict(rec.matching_evidence or {})
        evidence["target_role"] = target_role
        evidence["revoke_scope"] = rec.access_level
        rec.ai_action = Recommendation.AIAction.DOWNGRADE
        rec.matching_evidence = evidence
        rec.save(update_fields=["ai_action", "matching_evidence", "updated_at"])
        DeprovisioningService().queue_deprovisioning(rec.id)
        rec.refresh_from_db()
        self._audit(request, rec, "recommendation.queued_downgrade", {"target_role": target_role})
        return Response(self.get_serializer(rec).data)

    @action(detail=False, methods=["post"], url_path="batch-approve-verified")
    def batch_approve_verified(self, request):
        campaign_id = request.data.get("campaign_id")
        if not campaign_id:
            return Response(
                {"error": "campaign_id is required"}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(self.review_service.batch_approve_verified(campaign_id, request.user))

    @action(detail=False, methods=["get"])
    def my_reviews(self, request):
        recommendations = self.get_queryset().filter(reviewer=request.user)
        page = self.paginate_queryset(recommendations)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        return Response(self.get_serializer(recommendations, many=True).data)
