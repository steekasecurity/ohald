"""SystemViewSet actions for Custom Google Workspace Aliases & HTML Signature Machine."""

from django.contrib.contenttypes.models import ContentType
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.core.permissions import IsCompanyOrGlobalAdmin
from ..models import System, SystemAccess, SystemUser
from ..services.connector_factory import ConnectorFactory
from ..services.gws_alias_signature_service import GoogleWorkspaceAliasSignatureService


def _is_true(val) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"true", "1", "yes"}


class SystemGoogleWorkspaceActionsMixin:
    """Exposes live Google Workspace custom alias management and stubbed HTML signature actions."""

    @action(detail=True, methods=["get", "post"])
    def workspace_aliases(self, request, pk=None):
        """List (`GET`), dry-run preview, add, or remove custom Google Workspace aliases (`POST`)."""
        system = self.get_object()
        if system.connector_type != System.ConnectorType.GOOGLE_WORKSPACE:
            return Response(
                {"error": "This action is only supported on GOOGLE_WORKSPACE systems."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        connector = ConnectorFactory.get_connector(system)
        if request.method == "GET":
            user_email = (
                str(request.query_params.get("user_email") or request.query_params.get("primary_email") or "")
                .strip()
                .lower()
            )
            if not user_email:
                return Response(
                    {"error": "'user_email' query parameter is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                aliases = connector.list_user_aliases(user_email)
                source = "google_directory_live"
            except Exception:
                aliases = list(
                    SystemAccess.all_objects.filter(
                        user__system=system,
                        user__email__iexact=user_email,
                        resource_type="alias",
                    ).values_list("resource_id", flat=True)
                )
                source = "synced_cache"
            return Response(
                {"user_email": user_email, "aliases": sorted(set(aliases)), "source": source},
                status=status.HTTP_200_OK,
            )

        op = str(request.data.get("action") or "add").strip().lower()
        dry_run = _is_true(request.data.get("dry_run", False))
        if not dry_run and not IsCompanyOrGlobalAdmin().has_permission(request, self):
            return Response(
                {"detail": "Adding or removing Google Workspace aliases requires COMPANY_ADMIN or GLOBAL_ADMIN."},
                status=status.HTTP_403_FORBIDDEN,
            )

        primary = str(request.data.get("primary_email") or "").strip().lower()
        alias = str(request.data.get("alias_email") or "").strip().lower()
        if "@" not in primary or "@" not in alias:
            return Response(
                {"error": "Both 'primary_email' and 'alias_email' must be valid email addresses."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if dry_run:
            return Response(
                {
                    "status": "dry_run",
                    "action": op,
                    "primary_email": primary,
                    "alias_email": alias,
                    "planned_endpoint": (
                        f"POST https://admin.googleapis.com/admin/directory/v1/users/{primary}/aliases"
                        if op != "remove"
                        else f"DELETE https://admin.googleapis.com/admin/directory/v1/users/{primary}/aliases/{alias}"
                    ),
                },
                status=status.HTTP_200_OK,
            )

        try:
            su = SystemUser.all_objects.filter(system=system, email__iexact=primary).first()
            is_demo = bool((system.config or {}).get("demo_mode"))
            if is_demo and not su:
                su = SystemUser.all_objects.create(
                    system=system,
                    organization_id=system.organization_id,
                    user_id=primary,
                    email=primary,
                    name=primary.split("@")[0].replace(".", " ").title(),
                    status="active",
                )
            if op == "remove":
                res = (
                    {"status": "success", "action": "removed", "alias": alias}
                    if is_demo
                    else connector.remove_user_alias(primary, alias)
                )
                if su:
                    SystemAccess.all_objects.filter(
                        user=su, resource_type="alias", resource_id=alias
                    ).delete()
                event_type = "system.gws.alias_removed"
            else:
                res = (
                    {"status": "success", "action": "added", "alias": alias, "primaryEmail": primary}
                    if is_demo
                    else connector.add_user_alias(primary, alias)
                )
                if su:
                    connector.registry.register_access(
                        user=su,
                        account=None,
                        resource_type="alias",
                        resource_id=alias,
                        access_level="alias",
                    )
                event_type = "system.gws.alias_added"
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        AuditLog.all_objects.create(
            event_type=event_type,
            actor=request.user,
            content_type=ContentType.objects.get_for_model(System),
            object_id=str(system.id),
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={"primary_email": primary, "alias_email": alias},
            organization_id=system.organization_id,
        )
        return Response(res, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get", "post"])
    def workspace_alias_signature(self, request, pk=None):
        """Manage HTML signature templates & stubbed Gmail Send-As + Directory aliases on Google Workspace."""
        system = self.get_object()
        if system.connector_type != System.ConnectorType.GOOGLE_WORKSPACE:
            return Response(
                {"error": "This action is only supported on GOOGLE_WORKSPACE systems."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        svc = GoogleWorkspaceAliasSignatureService(system)
        if request.method == "GET":
            return Response(svc.get_machine_state(), status=status.HTTP_200_OK)

        op = str(request.data.get("action") or "apply_stub").strip().lower()
        dry_run = _is_true(request.data.get("dry_run", False))
        if (op == "save_template" or not dry_run) and not IsCompanyOrGlobalAdmin().has_permission(request, self):
            return Response(
                {"detail": "Saving templates or staging aliases requires COMPANY_ADMIN or GLOBAL_ADMIN."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if op == "save_template":
            return Response(svc.save_template(str(request.data.get("signature_html") or "")), status=status.HTTP_200_OK)

        try:
            res = svc.stage_alias_and_signature_stub(
                primary_email=str(request.data.get("primary_email") or ""),
                alias_email=str(request.data.get("alias_email") or ""),
                display_name=str(request.data.get("display_name") or ""),
                signature_html=request.data.get("signature_html"),
                make_default_send_as=_is_true(request.data.get("make_default_send_as", False)),
                dry_run=dry_run,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if not dry_run:
            AuditLog.all_objects.create(
                event_type="system.gws.alias_signature_stubbed",
                actor=request.user,
                content_type=ContentType.objects.get_for_model(System),
                object_id=str(system.id),
                outcome=AuditLog.Outcome.SUCCESS,
                metadata={
                    "primary_email": res["primary_email"],
                    "alias_email": res["alias_email"],
                    "mode": "STUB",
                },
                organization_id=system.organization_id,
            )
        return Response(res, status=status.HTTP_200_OK)
