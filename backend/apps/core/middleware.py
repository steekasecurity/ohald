import logging
import time
import uuid
from django.utils.deprecation import MiddlewareMixin
from rest_framework_simplejwt.authentication import JWTAuthentication
from .context import (
    clear_current_organization_id,
    set_current_organization_id,
    set_deny_all_context,
)
from .utils.redaction import scrub_body

logger = logging.getLogger("ohlad.audit.traffic")


class TenantMiddleware(MiddlewareMixin):
    """
    Middleware to set the current organization context based on the authenticated user.
    Enforces strict default-deny on unauthenticated or unassigned HTTP requests while
    allowing Global Admins cross-tenant visibility.
    """

    def process_request(self, request):
        user = getattr(request, "user", None)

        if not user or not user.is_authenticated:
            try:
                auth_result = JWTAuthentication().authenticate(request)
                if auth_result:
                    user, _ = auth_result
            except Exception:
                user = None

        if user and user.is_authenticated:
            org_id = getattr(user, "organization_id", None)
            role = getattr(user, "role", "")
            if org_id:
                set_current_organization_id(org_id)
            elif role == "GLOBAL_ADMIN" or getattr(user, "is_superuser", False):
                clear_current_organization_id()
            else:
                set_deny_all_context()
        else:
            set_deny_all_context()


class FullStackAuditMiddleware(MiddlewareMixin):
    """
    Captures raw request/response bodies with automatic redaction (Phase 16.6).
    Enables Repudiation proof while preventing Information Disclosure (STRIDE).
    """

    def process_request(self, request):
        request.trace_id = str(uuid.uuid4())
        request.start_time = time.time()

        if request.path.startswith("/api/"):
            content_type = request.META.get("CONTENT_TYPE", "application/json")
            try:
                raw_body = request.body
                scrubbed = scrub_body(raw_body, content_type)
                logger.info(
                    f"AUDIT REQ | {request.trace_id} | {request.method} {request.path} | Body: {scrubbed}"
                )
            except Exception:
                pass

    def process_response(self, request, response):
        trace_id = getattr(request, "trace_id", "UNKNOWN")
        duration = round(time.time() - getattr(request, "start_time", time.time()), 3)

        if request.path.startswith("/api/"):
            content_type = response.get("Content-Type", "application/json")
            try:
                scrubbed = scrub_body(response.content, content_type)
                logger.info(
                    f"AUDIT RES | {trace_id} | {response.status_code} | Duration: {duration}s | Body: {scrubbed}"
                )
            except Exception:
                pass

        clear_current_organization_id()
        return response
