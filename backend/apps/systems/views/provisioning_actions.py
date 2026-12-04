"""SystemViewSet actions for Salesforce User Profile Cloning & Zoom Phone Auto-Assignment."""

from django.contrib.contenttypes.models import ContentType
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.core.permissions import IsCompanyOrGlobalAdmin
from ..models import System, SystemUser
from ..services.connector_factory import ConnectorFactory
from ..services.connectors.salesforce_discovery import SalesforceEntitlementDiscovery
from ..services.connectors.zoom_phone import ZoomPhoneHelper
from ..services.salesforce_clone_service import SalesforceCloneService


def _is_true(val) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"true", "1", "yes"}


class SystemProvisioningActionsMixin:
    """Exposes tenant-isolated Salesforce profile cloning and Zoom Phone assignment endpoints."""

    @action(detail=True, methods=["get"])
    def discover_salesforce_user(self, request, pk=None):
        """Discover all cloneable elements & entitlements assigned to a reference Salesforce user."""
        system = self.get_object()
        if system.connector_type != System.ConnectorType.SALESFORCE:
            return Response(
                {"error": "This action is only supported on SALESFORCE systems."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        source_user = (request.query_params.get("source_user") or "").strip()
        if not source_user:
            return Response(
                {"error": "'source_user' query parameter (email or 005 Id) is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if (system.config or {}).get("demo_mode"):
            return Response(
                {
                    "source_user": {
                        "id": "005DEMO0001",
                        "email": source_user,
                        "profile_name": "Enterprise Sales AE",
                        "role_name": "Enterprise AE West",
                        "custom_fields": {"Chili_Piper_License__c": True, "Sales_Pod__c": "Enterprise-West"},
                    },
                    "permission_set_licenses": [{"name": "SalesCloudEinsteinPsl"}],
                    "package_licenses": [{"namespace": "Gong"}],
                    "permission_set_groups": [{"name": "Revenue_AE_Core"}],
                    "permission_sets": [{"name": "CPQ_Quote_Builder"}],
                    "public_groups_and_queues": [{"name": "West_Coast_Deal_Desk"}],
                    "territories": [{"name": "US_West_Enterprise"}],
                },
                status=status.HTTP_200_OK,
            )
        try:
            connector = ConnectorFactory.get_connector(system)
            bundle = SalesforceEntitlementDiscovery(connector).discover_user_profile_bundle(source_user)
            return Response(bundle, status=status.HTTP_200_OK)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"])
    def clone_salesforce_user(self, request, pk=None):
        """Preview (`dry_run=true`) or execute (`dry_run=false`) Salesforce user profile cloning."""
        system = self.get_object()
        if system.connector_type != System.ConnectorType.SALESFORCE:
            return Response(
                {"error": "This action is only supported on SALESFORCE systems."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dry_run = _is_true(request.data.get("dry_run", True))
        if not dry_run and not IsCompanyOrGlobalAdmin().has_permission(request, self):
            return Response(
                {"detail": "Live Salesforce user cloning requires COMPANY_ADMIN or GLOBAL_ADMIN."},
                status=status.HTTP_403_FORBIDDEN,
            )

        source_user = str(request.data.get("source_user") or "").strip()
        target_email = str(request.data.get("target_email") or "").strip()
        if not source_user or not target_email:
            return Response(
                {"error": "'source_user' and 'target_email' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (system.config or {}).get("demo_mode"):
            if not dry_run:
                SystemUser.all_objects.update_or_create(
                    system=system,
                    user_id=f"005DEMO_{target_email.split('@')[0]}",
                    defaults={
                        "organization_id": system.organization_id,
                        "email": target_email,
                        "name": f"{request.data.get('target_first_name', '')} {request.data.get('target_last_name', '')}".strip()
                        or target_email,
                        "role": "Enterprise Sales AE",
                        "status": "active",
                    },
                )
            result = {
                "status": "dry_run" if dry_run else "success",
                "dry_run": dry_run,
                "source_user": source_user,
                "target_email": target_email,
                "target_user_id": f"005DEMO_{target_email.split('@')[0]}",
                "applied": {
                    "profile": "Enterprise Sales AE",
                    "role": "Enterprise AE West",
                    "permission_sets": ["Revenue_AE_Core", "CPQ_Quote_Builder"],
                    "queues": ["West_Coast_Deal_Desk"],
                },
            }
        else:
            try:
                connector = ConnectorFactory.get_connector(system)
                result = SalesforceCloneService(connector).clone_user(
                    source_user=source_user,
                    target_email=target_email,
                    target_first_name=str(request.data.get("target_first_name") or ""),
                    target_last_name=str(request.data.get("target_last_name") or ""),
                    target_username=request.data.get("target_username") or None,
                    dry_run=dry_run,
                    exclude_categories=request.data.get("exclude_categories") or None,
                )
            except Exception as exc:
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if not dry_run:
            AuditLog.all_objects.create(
                event_type="system.salesforce.user_cloned",
                actor=request.user,
                content_type=ContentType.objects.get_for_model(System),
                object_id=str(system.id),
                outcome=(
                    AuditLog.Outcome.SUCCESS
                    if result.get("status") in {"success", "partial_success"}
                    else AuditLog.Outcome.FAILURE
                ),
                metadata={
                    "source_user": source_user,
                    "target_email": target_email,
                    "target_user_id": result.get("target_user_id"),
                    "applied": result.get("applied"),
                },
                organization_id=system.organization_id,
            )
        http_code = status.HTTP_200_OK if result.get("status") != "failed" else status.HTTP_400_BAD_REQUEST
        return Response(result, status=http_code)

    @action(detail=True, methods=["post"])
    def assign_zoom_phone(self, request, pk=None):
        """Preview (`dry_run=true`) or assign an unassigned Zoom Phone DID to a Zoom user."""
        system = self.get_object()
        if system.connector_type != System.ConnectorType.ZOOM:
            return Response(
                {"error": "This action is only supported on ZOOM systems."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dry_run = _is_true(request.data.get("dry_run", True))
        if not dry_run and not IsCompanyOrGlobalAdmin().has_permission(request, self):
            return Response(
                {"detail": "Live Zoom Phone assignment requires COMPANY_ADMIN or GLOBAL_ADMIN."},
                status=status.HTTP_403_FORBIDDEN,
            )

        user_email = str(request.data.get("user_email") or "").strip()
        if not user_email:
            return Response({"error": "'user_email' is required."}, status=status.HTTP_400_BAD_REQUEST)

        if (system.config or {}).get("demo_mode"):
            area = str(request.data.get("preferred_area_code") or "415").lstrip("+1")[:3] or "415"
            did = str(request.data.get("phone_number") or f"+1{area}5550142")
            if not dry_run:
                SystemUser.all_objects.update_or_create(
                    system=system,
                    user_id=f"zoom_{user_email}",
                    defaults={
                        "organization_id": system.organization_id,
                        "email": user_email,
                        "name": user_email.split("@")[0].replace(".", " ").title(),
                        "role": f"Licensed ({did})",
                        "status": "active",
                    },
                )
            res = {
                "status": "dry_run" if dry_run else "success",
                "dry_run": dry_run,
                "user_email": user_email,
                "assigned_phone_number": did,
            }
        else:
            connector = ConnectorFactory.get_connector(system)
            token = connector._get_access_token()
            if not token:
                return Response({"error": "Missing Zoom access_token."}, status=status.HTTP_400_BAD_REQUEST)

            su = SystemUser.all_objects.filter(system=system, email__iexact=user_email).first()
            helper = ZoomPhoneHelper(token, system.config or {}, org_id=system.organization_id)
            zoom_uid = su.user_id if su else (user_email if dry_run else helper.ensure_zoom_user(user_email))
            if not zoom_uid:
                return Response({"error": f"Unable to resolve Zoom user '{user_email}'."}, status=status.HTTP_400_BAD_REQUEST)

            res = helper.assign_phone_number(
                zoom_user_id=zoom_uid,
                preferred_area_code=request.data.get("preferred_area_code") or None,
                site_id=request.data.get("site_id") or None,
                exact_number=request.data.get("phone_number") or None,
                dry_run=dry_run,
            )
        if not dry_run:
            AuditLog.all_objects.create(
                event_type="system.zoom.phone_assigned",
                actor=request.user,
                content_type=ContentType.objects.get_for_model(System),
                object_id=str(system.id),
                outcome=AuditLog.Outcome.SUCCESS if res.get("status") in {"success", "already_assigned"} else AuditLog.Outcome.FAILURE,
                metadata={"user_email": user_email, "assigned_phone_number": res.get("assigned_phone_number")},
                organization_id=system.organization_id,
            )
        http_code = status.HTTP_200_OK if res.get("status") != "failed" else status.HTTP_400_BAD_REQUEST
        return Response(res, status=http_code)
