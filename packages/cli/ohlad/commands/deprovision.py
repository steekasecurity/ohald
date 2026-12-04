import typer
from typing import Optional
from ohlad.client import OhladClient
from rich.console import Console
from rich.table import Table

console = Console()

def deprovision_command(
    action: Optional[str] = typer.Argument(None, help="Action: list, execute"),
    id: Optional[int] = typer.Argument(None, help="ID of the pending request"),
):
    """
    Manage the "Strong Gate" for automated deprovisioning (Phase 14.3).
    """
    client = OhladClient()
    
    if action is None or action == "list":
        try:
            requests = client.get_deprovisioning_requests()
            if not requests:
                console.print("[yellow]No pending deprovisioning requests found.[/yellow]")
                return

            table = Table(title="🔒 Deprovisioning Strong Gate")
            table.add_column("ID", style="cyan")
            table.add_column("User", style="magenta")
            table.add_column("System", style="green")
            table.add_column("Status", style="bold yellow")
            table.add_column("Requested", style="dim")

            for r in requests:
                table.add_row(
                    str(r['id']),
                    r['user_email'],
                    r['system_name'],
                    r['status'],
                    r['requested_at']
                )
            
            console.print(table)
        except Exception as e:
            console.print(f"[red]Error fetching deprovisioning requests: {e}[/red]")
            raise typer.Exit(code=1)

    elif action == "execute":
        if id is None:
            console.print("[red]ID is required for execution.[/red]")
            raise typer.Exit(code=1)
        try:
            console.print(f"[bold red]EXECUTION MANDATED:[/bold red] Removing access for request {id}...")
            client.execute_deprovisioning(id)
            console.print(f"[green]Successfully executed deprovisioning. Access removed and verified.[/green]")
        except Exception as e:
            console.print(f"[red]Execution failed: {e}[/red]")
            raise typer.Exit(code=1)
