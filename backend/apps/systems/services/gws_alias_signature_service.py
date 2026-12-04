"""Google Workspace Alias & Allowlisted HTML Signature Machine Service."""

import html
from typing import Any, Dict, Optional

from django.db import transaction
from django.utils import timezone

from apps.core.utils.html_sanitizer import sanitize_allowlisted_html
from apps.systems.models import System
from apps.users.models import User

DEFAULT_SIGNATURE_HTML = (
    '<div style="font-family: Arial, sans-serif; font-size: 13px; color: #1e293b;">\n'
    '  <strong style="color: #0f172a;">{{full_name}}</strong><br/>\n'
    '  <span>{{title}} &bull; {{department}}</span><br/>\n'
    '  <a href="mailto:{{alias_email}}" style="color: #fa6862; text-decoration: none;">{{alias_email}}</a>\n'
    "</div>"
)

REQUIRED_GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/admin.directory.user.alias",
    "https://www.googleapis.com/auth/gmail.settings.basic",
    "https://www.googleapis.com/auth/gmail.settings.sharing",
]


class GoogleWorkspaceAliasSignatureService:
    """Manages HTML signature templates and stages Google Workspace alias + Gmail Send-As setup."""

    def __init__(self, system: System) -> None:
        self.system = system

    @staticmethod
    def sanitize_signature_html(raw_html: str) -> str:
        """Sanitize signature HTML through a strict tag, attribute, and URL-scheme allowlist."""
        return sanitize_allowlisted_html(raw_html)

    def get_machine_state(self) -> Dict[str, Any]:
        """Return the current HTML signature template, managed aliases, and stub status."""
        cfg = dict(self.system.config or {})
        machine = dict(cfg.get("workspace_signature_machine") or {})
        return {
            "mode": "STUB",
            "system_id": self.system.id,
            "system_name": self.system.name,
            "signature_html_template": machine.get("signature_html_template") or DEFAULT_SIGNATURE_HTML,
            "managed_aliases": list(machine.get("managed_aliases") or []),
            "required_oauth_scopes": REQUIRED_GOOGLE_SCOPES,
            "supported_variables": [
                "{{full_name}}",
                "{{title}}",
                "{{department}}",
                "{{primary_email}}",
                "{{alias_email}}",
            ],
        }

    @transaction.atomic
    def save_template(self, signature_html: str) -> Dict[str, Any]:
        """Sanitize and persist the default HTML signature template on `system.config`."""
        sanitized = self.sanitize_signature_html(signature_html)
        cfg = dict(self.system.config or {})
        machine = dict(cfg.get("workspace_signature_machine") or {})
        machine["signature_html_template"] = sanitized
        machine["updated_at"] = timezone.now().isoformat()
        cfg["workspace_signature_machine"] = machine
        self.system.config = cfg
        self.system.save(update_fields=["config"])
        return self.get_machine_state()

    def render_signature_html(
        self,
        template_html: str,
        primary_email: str,
        alias_email: str,
        display_name: Optional[str] = None,
    ) -> str:
        """Interpolate employee directory fields (escaped) into sanitized signature HTML."""
        sanitized = self.sanitize_signature_html(template_html)
        org_user = User.objects.filter(
            organization_id=self.system.organization_id, email__iexact=primary_email
        ).first()
        values = {
            "{{full_name}}": html.escape(
                display_name or (org_user.name if org_user and org_user.name else primary_email)
            ),
            "{{title}}": html.escape(org_user.title if org_user and org_user.title else "Team Member"),
            "{{department}}": html.escape(
                org_user.department if org_user and org_user.department else "Corporate"
            ),
            "{{primary_email}}": html.escape(primary_email),
            "{{alias_email}}": html.escape(alias_email),
        }
        rendered = sanitized
        for token, val in values.items():
            rendered = rendered.replace(token, val)
        return rendered

    @transaction.atomic
    def stage_alias_and_signature_stub(
        self,
        primary_email: str,
        alias_email: str,
        display_name: str = "",
        signature_html: Optional[str] = None,
        make_default_send_as: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Stage a Google Workspace Directory Alias + Gmail Send-As HTML Signature."""
        primary = primary_email.strip().lower()
        alias = alias_email.strip().lower()
        if "@" not in primary or "@" not in alias:
            raise ValueError("Both 'primary_email' and 'alias_email' must be valid email addresses.")

        state = self.get_machine_state()
        tpl = signature_html if signature_html is not None else state["signature_html_template"]
        rendered_html = self.render_signature_html(tpl, primary, alias, display_name or None)
        eff_display = display_name.strip() or primary

        planned_calls = [
            {
                "step": 1,
                "api": "Google Admin Directory API v1 (Stub)",
                "method": "POST",
                "endpoint": f"https://admin.googleapis.com/admin/directory/v1/users/{primary}/aliases",
                "body": {"alias": alias},
            },
            {
                "step": 2,
                "api": f"Gmail API v1 Send-As Settings (Domain-Wide Delegation subject={primary}, Stub)",
                "method": "POST",
                "endpoint": "https://gmail.googleapis.com/gmail/v1/users/me/settings/sendAs",
                "body": {
                    "sendAsEmail": alias,
                    "displayName": eff_display,
                    "signature": rendered_html,
                    "treatAsAlias": True,
                    "isDefault": bool(make_default_send_as),
                },
            },
        ]

        record = {
            "primary_email": primary,
            "alias_email": alias,
            "display_name": eff_display,
            "make_default_send_as": bool(make_default_send_as),
            "rendered_signature_html": rendered_html,
            "status": "STUBBED",
            "staged_at": timezone.now().isoformat(),
        }

        if not dry_run:
            cfg = dict(self.system.config or {})
            machine = dict(cfg.get("workspace_signature_machine") or {})
            existing = [
                item
                for item in (machine.get("managed_aliases") or [])
                if not (item.get("primary_email") == primary and item.get("alias_email") == alias)
            ]
            existing.insert(0, record)
            machine["managed_aliases"] = existing[:100]
            if signature_html is not None:
                machine["signature_html_template"] = self.sanitize_signature_html(signature_html)
            cfg["workspace_signature_machine"] = machine
            self.system.config = cfg
            self.system.save(update_fields=["config"])

        return {
            "status": "stubbed",
            "dry_run": dry_run,
            "primary_email": primary,
            "alias_email": alias,
            "display_name": eff_display,
            "rendered_signature_html": rendered_html,
            "planned_google_api_calls": planned_calls,
        }
