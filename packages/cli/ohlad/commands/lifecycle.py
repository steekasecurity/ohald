"""Analyst CLI commands for Rippling HRIS CSV import and JML Lifecycle Actions."""

from pathlib import Path

from rich.console import Console
from rich.table import Table
import typer

from ohlad.client import OhladClient

console = Console()
lifecycle_app = typer.Typer(help="Manage automated Joiner-Mover-Leaver provisioning & revocations.")


def import_hris_command(
    system_id: int = typer.Argument(..., help="System ID of the HRIS source of truth"),
    csv_file: Path = typer.Argument(..., help="Path to HRIS CSV export (e.g. Rippling)"),
    preset: str = typer.Option("rippling", "--preset", help="rippling|workday|bamboohr"),
) -> None:
    """Import an HRIS CSV export and evaluate Joiner/Mover/Leaver policies."""
    client = OhladClient()
    summary = client.import_hris_csv(system_id, csv_file.read_text(), preset=preset)
    console.print(
        f"[bold green]HRIS Import Complete[/bold green]: {summary['rows_processed']} rows "
        f"(Joiners={summary['joiners']}, Movers={summary['movers']}, Leavers={summary['leavers']}, "
        f"Lifecycle Actions={summary['lifecycle_actions_created']})"
    )


@lifecycle_app.command("list")
def list_lifecycle_command() -> None:
    """List planned, pending, and executed JML provisioning/deprovisioning actions."""
    client = OhladClient()
    actions = client.get_lifecycle_actions()
    table = Table(title="Automated Access Lifecycle (JML) Queue")
    table.add_column("ID")
    table.add_column("Trigger")
    table.add_column("Action")
    table.add_column("User")
    table.add_column("System")
    table.add_column("Role/Group")
    table.add_column("Status")
    for act in actions:
        table.add_row(
            str(act.get("id")),
            str(act.get("trigger")),
            str(act.get("action_type")),
            str(act.get("user_email")),
            str(act.get("system_name")),
            str(act.get("access_level")),
            str(act.get("status")),
        )
    console.print(table)


@lifecycle_app.command("execute")
def execute_lifecycle_command(
    action_id: int = typer.Argument(..., help="LifecycleAction ID to approve and execute"),
) -> None:
    """Approve and execute a queued JML provisioning or deprovisioning action."""
    client = OhladClient()
    res = client.approve_and_execute_lifecycle_action(action_id)
    console.print(f"[green]Action {action_id} -> {res.get('status')}[/green]")
