"""GlobalPolicy, DiscoveredSystem, and AIAnalyst ViewSets."""

from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.context import get_current_organization_id
from apps.core.mixins import TenantMixin
from apps.core.models import Organization
from apps.core.permissions import IsCompanyOrGlobalAdmin, IsGovernanceUser
from apps.systems.models import DiscoveredSystem

from ..models import GlobalPolicy
from ..serializers import DiscoveredSystemSerializer, GlobalPolicySerializer
from ..services.llm.analyst_reasoning import AIAnalystService


class GlobalPolicyViewSet(TenantMixin, viewsets.ModelViewSet):
    """ViewSet for CISO Global Policies (admin-only writes, governance reads)."""

    queryset = GlobalPolicy.objects.all()
    serializer_class = GlobalPolicySerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated(), IsGovernanceUser()]
        return [permissions.IsAuthenticated(), IsCompanyOrGlobalAdmin()]


class DiscoveredSystemViewSet(TenantMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only + ignore ViewSet for shadow systems discovered via cloud/SaaS hubs."""

    queryset = DiscoveredSystem.objects.all().order_by("-discovered_at")
    serializer_class = DiscoveredSystemSerializer
    permission_classes = [permissions.IsAuthenticated, IsGovernanceUser]

    def get_queryset(self):
        return super().get_queryset().filter(status=DiscoveredSystem.Status.PENDING)

    @action(detail=True, methods=["post"])
    def ignore(self, request, pk=None):
        system = self.get_object()
        system.status = DiscoveredSystem.Status.IGNORED
        system.save()
        return Response({"status": "System ignored."})


class AIAnalystViewSet(TenantMixin, viewsets.ViewSet):
    """ViewSet for natural-language governance reasoning."""

    permission_classes = [permissions.IsAuthenticated, IsGovernanceUser]

    def create(self, request):
        query = str(request.data.get("query") or "").strip()
        if not query:
            return Response({"error": "query is required"}, status=status.HTTP_400_BAD_REQUEST)
        if len(query) > 1000:
            return Response(
                {"error": "query must be 1000 characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        org_id = get_current_organization_id() or getattr(request.user, "organization_id", None)
        if org_id is None and (
            getattr(request.user, "is_superuser", False)
            or getattr(request.user, "role", "") == "GLOBAL_ADMIN"
        ):
            requested_org = request.data.get("organization_id")
            if requested_org:
                org_id = requested_org
            else:
                first_org = Organization.objects.order_by("created_at").first()
                org_id = first_org.id if first_org else None
        return Response({"answer": AIAnalystService().ask(query, org_id)})
