import json
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from ohlad.client import OhladClient

console = Console()


def verify_command(
    action: Optional[str] = typer.Argument(None, help="Action to perform: list, approve, reject"),
    id: Optional[int] = typer.Argument(None, help="ID of the verification request"),
    ledger_integrity: bool = typer.Option(
        False, "--ledger-integrity", help="Verify the SHA-256 tamper-evident AuditLog hash chain"
    ),
):
    """Manage Slack evidence extractions or verify SHA-256 audit ledger integrity."""
    client = OhladClient()

    if ledger_integrity:
        try:
            result = client.verify_audit_ledger()
            console.print(json.dumps(result, indent=2))
            if not result.get("verified"):
                raise typer.Exit(code=1)
            return
        except typer.Exit:
            raise
        except Exception as e:
            console.print(f"[red]Error verifying audit ledger: {e}[/red]")
            raise typer.Exit(code=1)

    if action is None or action == "list":
        try:
            verifications = client.get_verifications()
            if not verifications:
                console.print("[yellow]No pending verifications found.[/yellow]")
                return

            table = Table(title="Pending Slack Evidence Extractions")
            table.add_column("ID", style="cyan")
            table.add_column("System", style="magenta")
            table.add_column("Identities", style="green")
            table.add_column("Status", style="yellow")
            table.add_column("Created At", style="dim")

            for v in verifications:
                table.add_row(
                    str(v["id"]),
                    v["system_name"],
                    str(len(v["extracted_data"])),
                    v["status"],
                    v["created_at"],
                )
            console.print(table)
        except Exception as e:
            console.print(f"[red]Error fetching verifications: {e}[/red]")
            raise typer.Exit(code=1)

    elif action == "approve":
        if id is None:
            console.print("[red]ID is required for approval.[/red]")
            raise typer.Exit(code=1)
        try:
            client.approve_verification(id)
            console.print(
                f"[green]Approved verification {id}. Users imported and active reviews updated.[/green]"
            )
        except Exception as e:
            console.print(f"[red]Error approving verification: {e}[/red]")
            raise typer.Exit(code=1)

    elif action == "reject":
        if id is None:
            console.print("[red]ID is required for rejection.[/red]")
            raise typer.Exit(code=1)
        try:
            client.reject_verification(id)
            console.print(f"[yellow]Rejected verification {id} and notified Slack thread.[/yellow]")
        except Exception as e:
            console.print(f"[red]Error rejecting verification: {e}[/red]")
            raise typer.Exit(code=1)
