"""Simulate a signed Google Workspace Admin SDK user enable/disable push webhook."""

import argparse
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import django

BACKEND_PATH = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_PATH))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.test import Client  # noqa: E402

from apps.audit.models import AuditLog  # noqa: E402
from apps.reviews.models import LifecycleAction  # noqa: E402
from apps.systems.models import System  # noqa: E402
from apps.systems.services.identity_webhook_parser import extract_webhook_secret  # noqa: E402


def build_gws_payload(event: str, email: str, name: str, department: str, title: str) -> dict:
    """Build a realistic Google Workspace Admin SDK Reports Activity push notification."""
    return {
        "kind": "admin#reports#activity",
        "id": {"applicationName": "admin", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
        "actor": {"email": "google-admin@steekasecurity.demo"},
        "events": [
            {
                "type": "USER_SETTINGS",
                "name": event,
                "parameters": [
                    {"name": "USER_EMAIL", "value": email},
                    {"name": "FULL_NAME", "value": name},
                    {"name": "DEPARTMENT", "value": department},
                    {"name": "TITLE", "value": title},
                ],
            }
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate Google Workspace Identity Webhook")
    parser.add_argument(
        "--event",
        default="SUSPEND_USER",
        choices=["CREATE_USER", "UNSUSPEND_USER", "SUSPEND_USER", "DELETE_USER"],
        help="Google Workspace Admin SDK user lifecycle event",
    )
    parser.add_argument("--email", default="jordan.lee@steekasecurity.demo")
    parser.add_argument("--name", default="Jordan Lee")
    parser.add_argument("--department", default="Engineering")
    parser.add_argument("--title", default="Staff Platform Engineer")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("OHLAD_API_URL", "http://127.0.0.1:8000"),
        help="Running Ohlad backend URL (falls back to in-process Django client if offline)",
    )
    args = parser.parse_args()

    gws = (
        System.all_objects.filter(connector_type=System.ConnectorType.GOOGLE_WORKSPACE).first()
        or System.all_objects.filter(is_system_of_truth=True).first()
    )
    if gws is None:
        print("ERROR: No Google Workspace or HRIS system found. Run `make bootstrap-demo` first.")
        sys.exit(1)

    secret = extract_webhook_secret(gws)
    if not secret:
        print(f"ERROR: System '{gws.name}' (id={gws.id}) has no `webhook_secret` configured.")
        sys.exit(1)

    payload = build_gws_payload(args.event, args.email, args.name, args.department, args.title)
    raw_body = json.dumps(payload).encode("utf-8")
    ts = str(int(time.time()))
    sig = hmac.new(
        secret.encode("utf-8"), f"{ts}.".encode("utf-8") + raw_body, hashlib.sha256
    ).hexdigest()

    endpoint_path = f"/api/webhooks/identity/{gws.id}/"
    full_url = f"{args.base_url.rstrip('/')}{endpoint_path}"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Resource-State": "exists",
        "X-Goog-Channel-Token": secret,
        "X-Ohlad-Signature": f"t={ts},v1={sig}",
    }

    result = None
    transport_used = f"HTTP POST {full_url}"
    if full_url.startswith(("http://127.0.0.1", "http://localhost", "https://")):
        req = urllib.request.Request(full_url, data=raw_body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:  # nosec B310
                result = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError):
            result = None

    if result is None:
        transport_used = f"In-Process Django WSGI Client ({endpoint_path})"
        client = Client()
        resp = client.post(
            endpoint_path,
            data=raw_body,
            content_type="application/json",
            HTTP_HOST="localhost",
            HTTP_X_GOOG_RESOURCE_STATE="exists",
            HTTP_X_GOOG_CHANNEL_TOKEN=secret,
            HTTP_X_OHLAD_SIGNATURE=f"t={ts},v1={sig}",
        )
        if resp.status_code >= 400:
            print(f"Webhook failed ({resp.status_code}): {resp.content.decode('utf-8')}")
            sys.exit(1)
        result = resp.json()

    latest_audit = (
        AuditLog.all_objects.filter(
            organization_id=gws.organization_id, event_type="identity_webhook.processed"
        )
        .order_by("-timestamp")
        .first()
    )
    recent_actions = list(
        LifecycleAction.all_objects.filter(
            organization_id=gws.organization_id, user__email__iexact=args.email
        ).order_by("-created_at")[:5]
    )

    print("\n======================================================================")
    print(f"  Google Workspace Webhook Dispatched -> {result.get('transition')}")
    print("======================================================================")
    print(f"  Transport:        {transport_used}")
    print(f"  Event / Identity: {result.get('event')} -> {result.get('email')} (active={result.get('is_active')})")
    print(f"  JML Actions:      {result.get('actions_created')} created")
    for act in recent_actions:
        print(f"    - [{act.trigger}] {act.action_type} `{act.access_level}` on {act.system.name} ({act.status})")
    if latest_audit:
        print(f"  SHA-256 Audit:    {latest_audit.entry_hash[:24]}... ({latest_audit.event_type})")
    print("======================================================================\n")


if __name__ == "__main__":
    main()
