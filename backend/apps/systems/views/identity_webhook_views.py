"""Inbound Identity Lifecycle Webhook & Tenant-Scoped Demo Simulator Views."""

from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsCompanyOrGlobalAdmin
from ..models import System
from ..services.identity_webhook_service import (
    IdentityWebhookService,
    verify_identity_webhook_signature,
)


class IdentityLifecycleWebhookView(APIView):
    """Cryptographically verified webhook receiver for Google Workspace / Cloud Identity / IdPs."""

    authentication_classes = []
    permission_classes = []

    def post(self, request, system_id: int):
        system = System.all_objects.filter(id=system_id).first()
        if system is None:
            return Response({"error": "System not found."}, status=status.HTTP_404_NOT_FOUND)

        service = IdentityWebhookService()
        if not verify_identity_webhook_signature(system, request.body, request.headers):
            service.record_invalid_signature(system, request.META.get("REMOTE_ADDR"))
            return Response(
                {"error": "Invalid or missing webhook signature."},
                status=status.HTTP_403_FORBIDDEN,
            )

        resource_state = str(request.headers.get("X-Goog-Resource-State", "")).strip().lower()
        if resource_state == "sync":
            return Response({"status": "sync_acknowledged"}, status=status.HTTP_200_OK)

        payload = request.data if isinstance(request.data, dict) else {}
        try:
            result = service.process_identity_event(system, payload)
            return Response(result, status=status.HTTP_200_OK)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class IdentityWebhookSimulateView(APIView):
    """Authenticated admin-only tenant simulator for testing Google Workspace JML webhooks."""

    permission_classes = [permissions.IsAuthenticated, IsCompanyOrGlobalAdmin]

    def post(self, request, system_id: int):
        user = request.user
        is_global = getattr(user, "role", "") == "GLOBAL_ADMIN" or getattr(
            user, "is_superuser", False
        )
        qs = System.all_objects.filter(id=system_id)
        if not is_global:
            qs = qs.filter(organization_id=getattr(user, "organization_id", None))
        system = qs.first()
        if system is None:
            return Response({"error": "System not found."}, status=status.HTTP_404_NOT_FOUND)

        if isinstance(request.data, dict) and isinstance(request.data.get("events"), list):
            simulated_gws_payload = request.data
        else:
            event_name = str(request.data.get("event") or "SUSPEND_USER").strip().upper()
            email = str(request.data.get("email") or "").strip().lower()
            if not email:
                return Response({"error": "'email' is required."}, status=status.HTTP_400_BAD_REQUEST)

            params = [{"name": "USER_EMAIL", "value": email}]
            for key, param_name in (
                ("name", "FULL_NAME"),
                ("department", "DEPARTMENT"),
                ("title", "TITLE"),
                ("manager_email", "MANAGER_EMAIL"),
            ):
                if request.data.get(key):
                    params.append({"name": param_name, "value": str(request.data[key])})

            simulated_gws_payload = {
                "kind": "admin#reports#activity",
                "events": [{"type": "USER_SETTINGS", "name": event_name, "parameters": params}],
            }
        try:
            result = IdentityWebhookService().process_identity_event(
                system, simulated_gws_payload, actor=user
            )
            return Response(result, status=status.HTTP_200_OK)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
