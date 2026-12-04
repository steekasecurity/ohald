from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from ohlad.client import OhladClient

console = Console()


def policy_command(
    action: Optional[str] = typer.Argument(None, help="Action: list, create"),
    name: Optional[str] = typer.Option(None, "--name", help="Policy name (for create)"),
    rule_type: str = typer.Option(
        "BIRTHRIGHT", "--type", help="Rule type: BIRTHRIGHT, LEAVER_REVOKE, DENY, MANDATORY"
    ),
    enforcement_mode: str = typer.Option(
        "REQUIRE_APPROVAL", "--mode", help="DRY_RUN, REQUIRE_APPROVAL, or AUTO_ENFORCE"
    ),
    target_system: Optional[int] = typer.Option(None, "--system", help="Target System ID"),
    department: Optional[str] = typer.Option(None, "--department", help="Department filter"),
    role: Optional[str] = typer.Option(None, "--role", help="Role / clone:<email> / zoom_phone:auto"),
):
    """List or create Global Security & Lifecycle Policies."""
    client = OhladClient()

    if action is None or action == "list":
        try:
            policies = client.get_policies()
            if not policies:
                console.print("[yellow]No active security policies found.[/yellow]")
                return

            table = Table(title="Global Security & Lifecycle Policies")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            table.add_column("Type", style="bold red")
            table.add_column("Mode", style="blue")
            table.add_column("Dept", style="green")
            table.add_column("Role", style="yellow")
            table.add_column("Active", style="dim")

            for p in policies:
                table.add_row(
                    str(p["id"]),
                    p["name"],
                    p["rule_type"],
                    p.get("enforcement_mode", "REQUIRE_APPROVAL"),
                    p.get("restricted_department") or "ANY",
                    p.get("restricted_role") or "ANY",
                    "Yes" if p["is_active"] else "No",
                )
            console.print(table)
        except Exception as e:
            console.print(f"[red]Error fetching policies: {e}[/red]")
            raise typer.Exit(code=1)

    elif action == "create":
        if not name:
            console.print("[red]--name is required when creating a policy.[/red]")
            raise typer.Exit(code=1)
        try:
            created = client.create_policy(
                {
                    "name": name,
                    "rule_type": rule_type.upper(),
                    "enforcement_mode": enforcement_mode.upper(),
                    "target_system": target_system,
                    "restricted_department": department or "",
                    "restricted_role": role or "",
                    "is_active": True,
                }
            )
            console.print(f"[green]Created policy '{created['name']}' (ID: {created['id']}).[/green]")
        except Exception as e:
            console.print(f"[red]Error creating policy: {e}[/red]")
            raise typer.Exit(code=1)
