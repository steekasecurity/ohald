"""Analyst CLI commands for Near-Real-Time Connector Studio (`ohlad connector ...`)."""

import json
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.table import Table
import typer

from ohlad.client import OhladClient

console = Console()
connector_app = typer.Typer(help="Near-real-time declarative connector generator & previewer.")


@connector_app.command("generate")
def generate_command(
    name: str = typer.Option(..., "--name", help="Target SaaS/enterprise system name"),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="HTTPS API base URL"),
    auth_type: Optional[str] = typer.Option(None, "--auth-type", help="bearer|api_key_header|basic|oauth2_client_credentials"),
    openapi: Optional[Path] = typer.Option(None, "--openapi", help="Path to OpenAPI JSON/YAML spec"),
    sample_json: Optional[Path] = typer.Option(None, "--sample-json", help="Path to sample user JSON payload"),
    output: Optional[Path] = typer.Option(None, "--output", help="Write generated ConnectorManifest JSON to file"),
    scaffold_dir: Optional[Path] = typer.Option(None, "--scaffold-dir", help="Emit Python connector + pytest files"),
    register: bool = typer.Option(False, "--register", help="Immediately register active CUSTOM_REST System in Ohlad"),
    credentials: str = typer.Option("{}", "--credentials", help="JSON credentials string when --register is used"),
) -> None:
    """Generate a validated ConnectorManifest (and optional Python code) in sub-second time."""
    client = OhladClient()
    spec_text = openapi.read_text() if openapi else None
    sample_text = sample_json.read_text() if sample_json else None
    creds_dict = json.loads(credentials) if credentials else {}

    result = client.generate_connector(
        system_name=name,
        base_url=base_url,
        auth_type=auth_type,
        openapi_spec=spec_text,
        sample_user_json=sample_text,
        create_system=register,
        credentials=creds_dict,
    )
    manifest = result["manifest"]
    if output:
        output.write_text(json.dumps(manifest, indent=2))
        console.print(f"[green]Saved ConnectorManifest to {output}[/green]")

    if scaffold_dir and result.get("scaffold"):
        scaffold_dir.mkdir(parents=True, exist_ok=True)
        mod_file = scaffold_dir / result["scaffold"].get("module_filename", "custom_connector.py")
        tst_file = scaffold_dir / f"test_{mod_file.name}"
        mod_file.write_text(result["scaffold"]["connector_code"])
        tst_file.write_text(result["scaffold"]["test_code"])
        console.print(f"[green]Scaffolded Python connector at {mod_file} and {tst_file}[/green]")

    if result.get("system_id"):
        console.print(f"[bold green]Registered System ID {result['system_id']} ({name})[/bold green]")
    else:
        console.print_json(data=manifest)


@connector_app.command("preview")
def preview_command(
    manifest_file: Path = typer.Option(..., "--manifest", help="Path to ConnectorManifest JSON file"),
    credentials: str = typer.Option("{}", "--credentials", help="JSON credentials for dry-run preview"),
) -> None:
    """Execute a non-mutating dry-run preview of a ConnectorManifest."""
    client = OhladClient()
    manifest = json.loads(manifest_file.read_text())
    creds = json.loads(credentials)
    preview = client.preview_connector(manifest, creds)

    table = Table(title=f"Connector Preview ({preview['sample_count']} users sampled)")
    table.add_column("External ID")
    table.add_column("Email")
    table.add_column("Name")
    table.add_column("Role")
    table.add_column("Status")
    for usr in preview.get("sample_users", []):
        table.add_row(
            str(usr.get("user_id")),
            str(usr.get("email")),
            str(usr.get("name")),
            str(usr.get("role")),
            str(usr.get("status")),
        )
    console.print(table)


@connector_app.command("clone-salesforce")
def clone_salesforce_command(
    system_id: int = typer.Option(..., "--system-id", help="Salesforce System ID in Ohlad"),
    source_user: str = typer.Option(..., "--source", help="Reference Salesforce user email or 005 Id"),
    target_email: str = typer.Option(..., "--target-email", help="New or existing target user email"),
    first_name: str = typer.Option("", "--first-name", help="Target first name"),
    last_name: str = typer.Option("", "--last-name", help="Target last name"),
    execute: bool = typer.Option(False, "--execute", help="Execute live clone (defaults to dry-run preview)"),
) -> None:
    """Discover all Salesforce entitlements on --source and clone onto --target-email."""
    client = OhladClient()
    result = client.clone_salesforce_user(
        system_id=system_id,
        source_user=source_user,
        target_email=target_email,
        first_name=first_name,
        last_name=last_name,
        dry_run=not execute,
    )
    console.print_json(data=result)


@connector_app.command("assign-zoom-phone")
def assign_zoom_phone_command(
    system_id: int = typer.Option(..., "--system-id", help="Zoom System ID in Ohlad"),
    user_email: str = typer.Option(..., "--email", help="Target Zoom user email"),
    area_code: Optional[str] = typer.Option(None, "--area-code", help="Preferred area code (e.g. +1415 or 415)"),
    site_id: Optional[str] = typer.Option(None, "--site-id", help="Optional Zoom Phone site ID"),
    execute: bool = typer.Option(False, "--execute", help="Execute live DID assignment (defaults to dry-run)"),
) -> None:
    """Pick an unassigned Zoom Phone DID and preview or assign it to --email."""
    client = OhladClient()
    result = client.assign_zoom_phone(
        system_id=system_id,
        user_email=user_email,
        preferred_area_code=area_code,
        site_id=site_id,
        dry_run=not execute,
    )
    console.print_json(data=result)


@connector_app.command("add-gws-alias")
def add_gws_alias_command(
    system_id: int = typer.Option(..., "--system-id", help="Google Workspace System ID in Ohlad"),
    primary_email: str = typer.Option(..., "--primary-email", help="Primary Google Workspace email"),
    alias_email: str = typer.Option(..., "--alias-email", help="Custom Google Workspace alias to add/remove"),
    remove: bool = typer.Option(False, "--remove", help="Remove the alias instead of adding it"),
    execute: bool = typer.Option(False, "--execute", help="Execute live Google Admin SDK call (defaults to dry-run)"),
) -> None:
    """Preview or execute adding (or removing) a custom Google Workspace email alias."""
    client = OhladClient()
    result = client.manage_workspace_alias(
        system_id=system_id,
        primary_email=primary_email,
        alias_email=alias_email,
        action="remove" if remove else "add",
        dry_run=not execute,
    )
    console.print_json(data=result)
