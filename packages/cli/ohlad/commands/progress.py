import typer
from typing import Optional
from ohlad.client import OhladClient
from rich.console import Console
from rich.table import Table

console = Console()

def progress_command(
    campaign_id: int = typer.Argument(..., help="ID of the campaign to track progress"),
):
    """
    Report on partial results and delinquent managers (Phase 14.4).
    """
    client = OhladClient()
    try:
        data = client.get_report(campaign_id)
        
        # 1. Summary Header
        campaign = data['campaign']
        console.print(f"\n[bold cyan]PROGRESS REPORT: {campaign['name']}[/bold cyan]")
        console.print(f"Status: {campaign['status']}\n")

        # 2. Delinquency Table
        delinquents = data.get('delinquent_reviewers', [])
        if delinquents:
            table = Table(title="🚨 Delinquent Managers (Outstanding Reviews)")
            table.add_column("Manager", style="magenta")
            table.add_column("Email", style="green")
            table.add_column("Pending Items", style="bold red")

            for d in delinquents:
                table.add_row(
                    d['name'],
                    d['email'],
                    str(d['count'])
                )
            console.print(table)
        else:
            console.print("[green]All managers have completed their assignments.[/green]")

        # 3. System Sync Progress
        pending_syncs = data.get('pending_syncs', [])
        if pending_syncs:
            s_table = Table(title="⚠️ Incomplete Data Collections")
            s_table.add_column("System", style="cyan")
            s_table.add_column("Requested At", style="dim")

            for s in pending_syncs:
                s_table.add_row(s['system'], s['requested_at'])
            console.print(s_table)

    except Exception as e:
        console.print(f"[red]Error fetching progress: {e}[/red]")
        raise typer.Exit(code=1)
