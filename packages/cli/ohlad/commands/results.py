import json
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from ohlad.client import OhladClient

console = Console()


def results_command(
    campaign_id: Optional[int] = typer.Argument(None, help="Campaign ID to view details"),
    as_json: bool = typer.Option(False, "--json", help="Output structured JSON findings"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """View access review campaigns or detailed findings."""
    client = OhladClient(api_url=api_url)
    try:
        if campaign_id:
            recs = client.get_recommendations(campaign_id)
            if as_json:
                typer.echo(json.dumps(recs, indent=2))
                return
            if not recs:
                console.print(f"[yellow]No recommendations found for Campaign {campaign_id}.[/yellow]")
                return

            table = Table(title=f"Campaign {campaign_id} Findings")
            table.add_column("User", style="cyan")
            table.add_column("System", style="blue")
            table.add_column("Role", style="white")
            table.add_column("Action", style="magenta")
            table.add_column("Status", style="yellow")
            table.add_column("Reason", style="dim")

            for r in recs:
                table.add_row(
                    str(r.get("user_name") or r.get("user_email", "Unknown")),
                    str(r.get("system_name") or ""),
                    str(r.get("access_level") or ""),
                    r.get("ai_action", "N/A"),
                    r.get("status", "N/A"),
                    r.get("ai_citation", "")[:60],
                )
            console.print(table)
        else:
            campaigns = client.get_campaigns()
            if as_json:
                typer.echo(json.dumps(campaigns, indent=2))
                return
            if not campaigns:
                console.print("[yellow]No campaigns found.[/yellow]")
                return

            table = Table(title="Access Review Campaigns")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            table.add_column("Scope", style="blue")
            table.add_column("Status", style="green")
            table.add_column("Users", style="dim")

            for c in campaigns:
                table.add_row(
                    str(c["id"]),
                    c["name"],
                    str(c.get("review_scope", "ALL_ACCESS")),
                    c["status"],
                    str(c["total_users"]),
                )
            console.print(table)
    except Exception as e:
        console.print(f"[red]Failed to fetch results: {e}[/red]")
        raise typer.Exit(code=1)


def complete_review_command(
    campaign_id: int = typer.Argument(..., help="ID of the campaign to finalize"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """Finalize an access review campaign and queue approved revocations."""
    client = OhladClient(api_url=api_url)
    try:
        with console.status(f"[bold green]Finalizing Campaign {campaign_id}..."):
            client.complete_campaign(campaign_id)
        console.print(f"[bold green]SUCCESS:[/bold green] Campaign {campaign_id} finalized.")
        console.print("Pending revocations have been queued in the Analyst strong gate.")
    except Exception as e:
        console.print(f"[red]Error finalizing campaign: {e}[/red]")
        raise typer.Exit(code=1)


def non_responders_command(
    campaign_id: Optional[int] = typer.Option(None, "--campaign", "-c", help="Campaign ID"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """Identify delinquent reviewers and pending Slack collections for active campaigns."""
    client = OhladClient(api_url=api_url)
    try:
        target_ids = [campaign_id] if campaign_id else [
            c["id"] for c in client.get_campaigns() if c.get("status") == "ACTIVE"
        ]
        if not target_ids:
            typer.echo("No active campaigns found.")
            return
        for cid in target_ids:
            report = client.get_report(cid)
            delinq = report.get("delinquent_reviewers") or []
            syncs = report.get("pending_syncs") or []
            typer.echo(f"\nCampaign {cid} ({report['campaign']['name']}):")
            if not delinq and not syncs:
                typer.echo("  All reviewers and system owners are up to date.")
                continue
            for rev in delinq:
                typer.echo(f"  - Reviewer {rev.get('email') or rev.get('name')}: {rev['count']} pending")
            for ps in syncs:
                typer.echo(f"  - Pending Slack Evidence: {ps['system']} (since {ps['requested_at']})")
    except Exception as e:
        typer.echo(f"Failed to fetch non-responders: {e}", err=True)
        raise typer.Exit(code=1)
