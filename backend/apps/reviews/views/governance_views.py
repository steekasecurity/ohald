"""Deprovisioning Strong-Gate and JML LifecycleAction ViewSets (re-exports policy/analyst views)."""

from django.contrib.contenttypes.models import ContentType
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.core.context import get_current_organization_id
from apps.core.mixins import TenantMixin
from apps.core.permissions import IsGovernanceUser, IsSecurityAnalyst

from ..models import LifecycleAction, PendingDeprovisioning
from ..serializers import LifecycleActionSerializer, PendingDeprovisioningSerializer
from ..services.deprovisioning.service import DeprovisioningService
from ..services.lifecycle import JMLAutomationService
from ..services.remediation.ticket_tracker import TicketRemediationTracker
from ..services.review_service import is_self_target_recommendation
from .policy_and_analyst_views import (
    AIAnalystViewSet,
    DiscoveredSystemViewSet,
    GlobalPolicyViewSet,
)


def _is_admin_actor(user) -> bool:
    return bool(
        getattr(user, "is_superuser", False)
        or getattr(user, "role", "") in ("GLOBAL_ADMIN", "COMPANY_ADMIN")
    )


class DeprovisioningExecutionViewSet(TenantMixin, viewsets.ReadOnlyModelViewSet):
    """Strong-gate read-only + action ViewSet for campaign revocations with SoD checks."""

    queryset = PendingDeprovisioning.objects.select_related("recommendation__user").order_by(
        "-requested_at"
    )
    serializer_class = PendingDeprovisioningSerializer
    permission_classes = [permissions.IsAuthenticated, IsSecurityAnalyst]
    service = DeprovisioningService()

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS or self.action == "reject":
            return [permissions.IsAuthenticated(), IsGovernanceUser()]
        return [permissions.IsAuthenticated(), IsSecurityAnalyst()]

    def get_queryset(self):
        return super().get_queryset().exclude(status__in=["EXECUTED", "REJECTED"])

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        pending = self.get_object()
        if is_self_target_recommendation(pending.recommendation, request.user):
            return Response(
                {"error": "Separation of Duties: You cannot approve a revocation for yourself."},
                status=status.HTTP_403_FORBIDDEN,
            )
        was_locked = pending.status == PendingDeprovisioning.Status.LOCKED_BY_GUARDRAIL
        if was_locked and getattr(request.user, "role", "") != "GLOBAL_ADMIN" and not getattr(request.user, "is_superuser", False):
            log = dict(pending.execution_log or {})
            log["guardrail_unlocked_by"] = str(request.user.id)
            pending.execution_log = log
            pending.save(update_fields=["execution_log"])
        self.service.approve_execution(pending.id, request.user)
        return Response({"status": "Revocation approved for execution."})

    @action(detail=True, methods=["post"])
    def execute(self, request, pk=None):
        pending = self.get_object()
        unlocked_by = (pending.execution_log or {}).get("guardrail_unlocked_by")
        if (
            unlocked_by
            and unlocked_by == str(request.user.id)
            and getattr(request.user, "role", "") != "GLOBAL_ADMIN"
            and not getattr(request.user, "is_superuser", False)
        ):
            return Response(
                {
                    "error": (
                        "Separation of Duties: Guardrail-locked revocations require a second "
                        "Security Analyst or Global Admin to execute."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            if self.service.execute_revocation(pending.id):
                return Response({"status": "Technical revocation completed successfully."})
            pending.recommendation.refresh_from_db()
            if pending.recommendation.remediation_ticket_id:
                return Response(
                    {
                        "status": "Escalated to ITSM ticket for manual fulfillment.",
                        "ticket_id": pending.recommendation.remediation_ticket_id,
                    },
                    status=status.HTTP_200_OK,
                )
            return Response(
                {"error": "Technical execution failed or escalated to ITSM. Check logs."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        pending = self.get_object()
        if is_self_target_recommendation(pending.recommendation, request.user):
            return Response(
                {"error": "Separation of Duties: You cannot reject a revocation for yourself."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if pending.status == PendingDeprovisioning.Status.LOCKED_BY_GUARDRAIL and not _is_admin_actor(
            request.user
        ):
            return Response(
                {"error": "Guardrail-locked revocations require Admin authorization to reject."},
                status=status.HTTP_403_FORBIDDEN,
            )
        pending.status = PendingDeprovisioning.Status.REJECTED
        pending.approved_by = request.user
        pending.save()
        AuditLog.all_objects.create(
            organization_id=pending.organization_id,
            event_type="deprovisioning.rejected",
            actor=request.user,
            content_type=ContentType.objects.get_for_model(PendingDeprovisioning),
            object_id=str(pending.id),
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={"recommendation_id": pending.recommendation_id},
        )
        return Response({"status": "Deprovisioning request rejected."})


class LifecycleActionViewSet(TenantMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only + gated action ViewSet for JML provisioning/deprovisioning with SoD."""

    queryset = LifecycleAction.objects.select_related("user", "system").order_by("-created_at")
    serializer_class = LifecycleActionSerializer
    permission_classes = [permissions.IsAuthenticated, IsGovernanceUser]
    jml_service = JMLAutomationService()

    @staticmethod
    def _is_self_action(action_obj: LifecycleAction, user) -> bool:
        if getattr(user, "is_superuser", False) or getattr(user, "role", "") == "GLOBAL_ADMIN":
            return False
        if action_obj.user_id and str(action_obj.user_id) == str(user.id):
            return True
        ext = (action_obj.external_user_id or "").strip().lower()
        return bool(ext and ext == (user.email or "").strip().lower())

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        action_obj = self.get_object()
        if self._is_self_action(action_obj, request.user):
            return Response(
                {
                    "error": (
                        "Separation of Duties: You cannot self-approve a lifecycle action "
                        "targeting your own identity."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        was_locked = action_obj.status == LifecycleAction.Status.LOCKED_BY_GUARDRAIL
        if was_locked and not _is_admin_actor(request.user):
            return Response(
                {"error": "Guardrail-locked actions require Company or Global Admin approval."},
                status=status.HTTP_403_FORBIDDEN,
            )
        updated = self.jml_service.approve_action(action_obj.id, request.user)
        if was_locked and getattr(request.user, "role", "") != "GLOBAL_ADMIN" and not getattr(request.user, "is_superuser", False):
            log = dict(updated.execution_log or {})
            log["guardrail_unlocked_by"] = str(request.user.id)
            updated.execution_log = log
            updated.save(update_fields=["execution_log"])
        return Response(LifecycleActionSerializer(updated, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def execute(self, request, pk=None):
        action_obj = self.get_object()
        unlocked_by = (action_obj.execution_log or {}).get("guardrail_unlocked_by")
        if (
            unlocked_by
            and unlocked_by == str(request.user.id)
            and getattr(request.user, "role", "") != "GLOBAL_ADMIN"
            and not getattr(request.user, "is_superuser", False)
        ):
            return Response(
                {
                    "error": (
                        "Separation of Duties: Guardrail-locked actions require a distinct "
                        "operator to execute."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            updated = self.jml_service.execute_action(action_obj.id)
            return Response(LifecycleActionSerializer(updated, context={"request": request}).data)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        action_obj = self.get_object()
        if self._is_self_action(action_obj, request.user):
            return Response(
                {"error": "Separation of Duties: You cannot reject your own lifecycle action."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if action_obj.status == LifecycleAction.Status.LOCKED_BY_GUARDRAIL and not _is_admin_actor(
            request.user
        ):
            return Response(
                {"error": "Guardrail-locked actions require Company or Global Admin rejection."},
                status=status.HTTP_403_FORBIDDEN,
            )
        action_obj.status = LifecycleAction.Status.REJECTED
        action_obj.approved_by = request.user
        action_obj.save()
        AuditLog.all_objects.create(
            organization_id=action_obj.organization_id,
            event_type="lifecycle_action.rejected",
            actor=request.user,
            content_type=ContentType.objects.get_for_model(LifecycleAction),
            object_id=str(action_obj.id),
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={"external_user_id": action_obj.external_user_id, "system": action_obj.system.name},
        )
        return Response(LifecycleActionSerializer(action_obj, context={"request": request}).data)

    @action(detail=False, methods=["post"])
    def reconcile_tickets(self, request):
        """Poll tenant ITSM tickets and verify downstream remediation."""
        org_id = get_current_organization_id() or getattr(request.user, "organization_id", None)
        summary = TicketRemediationTracker().reconcile_organization_tickets(org_id)
        return Response(summary)


__all__ = [
    "AIAnalystViewSet",
    "DeprovisioningExecutionViewSet",
    "DiscoveredSystemViewSet",
    "GlobalPolicyViewSet",
    "LifecycleActionViewSet",
]
