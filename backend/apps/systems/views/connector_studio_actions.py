"""Connector Studio ViewSet mixin (`generate_connector` and `preview_connector` actions)."""

import json

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import IsCompanyOrGlobalAdmin

from ..models import System
from ..services.connectors.manifest import SSRFValidationError


class SystemConnectorStudioMixin:
    """Mixin exposing declarative ConnectorManifest generation and live dry-run preview."""

    @action(detail=False, methods=["post"])
    def generate_connector(self, request):
        """Generate a declarative ConnectorManifest (and optional Python scaffold / active System)."""
        system_name = request.data.get("system_name") or request.data.get("name")
        if not system_name:
            return Response(
                {"error": "'system_name' is required."}, status=status.HTTP_400_BAD_REQUEST
            )
        if request.data.get("create_system") and not IsCompanyOrGlobalAdmin().has_permission(
            request, self
        ):
            return Response(
                {"error": "Company or Global Admin role is required to persist a new system."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            generated = self.generator_service.generate_manifest(
                system_name=system_name,
                base_url=request.data.get("base_url"),
                auth_type=request.data.get("auth_type"),
                auth_config=request.data.get("auth_config"),
                openapi_spec=request.data.get("openapi_spec"),
                sample_user_json=request.data.get("sample_user_json"),
                docs_hint=request.data.get("docs_hint"),
            )
            scaffold = self.generator_service.scaffold_python_connector(
                system_name, generated["manifest"]
            )
            system_id = None
            http_code = status.HTTP_200_OK

            if request.data.get("create_system"):
                raw_creds = request.data.get("credentials") or {}
                creds_str = raw_creds if isinstance(raw_creds, str) else json.dumps(raw_creds)
                org_id = getattr(request.user, "organization_id", None)
                created = System.objects.create(
                    name=system_name,
                    type=System.SystemType.SAAS,
                    connector_type=System.ConnectorType.CUSTOM_REST,
                    status=System.SystemStatus.ACTIVE,
                    credentials=creds_str,
                    config={"manifest": generated["manifest"]},
                    organization_id=org_id,
                )
                system_id = created.id
                http_code = status.HTTP_201_CREATED

            return Response(
                {
                    "status": "Connector generated successfully",
                    "connector_type": generated["connector_type"],
                    "system_id": system_id,
                    "manifest": generated["manifest"],
                    "scaffold": scaffold,
                },
                status=http_code,
            )
        except SSRFValidationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=["post"])
    def preview_connector(self, request):
        """Dry-run preview a generated ConnectorManifest against live/test credentials."""
        manifest = request.data.get("manifest")
        credentials = request.data.get("credentials") or {}
        if not manifest:
            return Response(
                {"error": "'manifest' is required."}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            preview = self.generator_service.preview_manifest(manifest, credentials)
            return Response(preview, status=status.HTTP_200_OK)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"])
    def submit_manual_evidence(self, request, pk=None):
        """Stage (or auto-approve) CSV/pasted user evidence for a DISCONNECTED system from the UI."""
        from ..models import ExtractionVerification, SystemSyncRequest
        from ..services.slack_evidence_extractor import (
            parse_csv_bytes,
            parse_plain_text_users,
        )
        from ..services.sync_service import SystemSyncService

        system = self.get_object()
        uploaded = request.FILES.get("file")
        csv_text = request.data.get("csv_text")
        text_content = str(request.data.get("text_content") or "").strip()

        extracted_users = []
        if uploaded:
            extracted_users.extend(parse_csv_bytes(uploaded.read()))
        elif csv_text:
            extracted_users.extend(parse_csv_bytes(str(csv_text).encode("utf-8")))

        if text_content:
            if "," in text_content.splitlines()[0] and "email" in text_content.splitlines()[0].lower():
                extracted_users.extend(parse_csv_bytes(text_content.encode("utf-8")))
            if not extracted_users:
                extracted_users.extend(parse_plain_text_users(text_content))

        if not extracted_users:
            return Response(
                {"error": "No valid user email addresses found in the uploaded CSV or pasted text."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sync_req = SystemSyncRequest.objects.create(
            system=system,
            organization_id=system.organization_id,
            requester_id=str(request.user.id),
            status=SystemSyncRequest.Status.PENDING,
            channel_id=system.system_owner_slack_id or f"ui:{request.user.email}",
            thread_ts=f"manual-{system.id}-{SystemSyncRequest.all_objects.count() + 1}",
        )
        verif = ExtractionVerification.objects.create(
            sync_request=sync_req,
            organization_id=system.organization_id,
            extracted_data=extracted_users,
            metadata={"source": "web_console_manual", "is_stale": False},
        )
        auto_approve = str(request.data.get("auto_approve", "")).lower() in ("true", "1", "yes")
        if auto_approve:
            SystemSyncService().confirm_verification(verif.id, request.user)
        return Response(
            {
                "status": "approved" if auto_approve else "staged",
                "verification_id": verif.id,
                "users_extracted": len(extracted_users),
            },
            status=status.HTTP_201_CREATED,
        )
