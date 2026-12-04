import typer
import json
import csv
from pathlib import Path
from typing import Optional
from ohlad.client import OhladClient

def sync_command(
    system_id: int = typer.Argument(..., help="System ID to sync"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Trigger a sync for the specified system.
    """
    client = OhladClient(api_url=api_url)
    try:
        client.sync_system(system_id)
        typer.echo(f"Sync initiated for system {system_id}")
    except Exception as e:
        typer.echo(f"Sync failed: {e}", err=True)
        raise typer.Exit(code=1)

def push_command(
    system_id: int = typer.Argument(..., help="System ID to push data to"),
    file: Path = typer.Argument(..., help="Path to data file (JSON or CSV)", exists=True, file_okay=True, dir_okay=False, readable=True),
    format: str = typer.Option("json", help="Format of the data (json or csv)"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Push data to the specified system.
    """
    client = OhladClient(api_url=api_url)
    try:
        data = None
        if format == "json":
            with open(file, "r") as f:
                data = json.load(f)
        elif format == "csv":
            with open(file, "r") as f:
                reader = csv.DictReader(f)
                data = list(reader)
        else:
             raise ValueError(f"Unsupported format: {format}")

        result = client.ingest_data(system_id, data, format=format)
        typer.echo(f"Data pushed successfully: {result}")
    except Exception as e:
        typer.echo(f"Push failed: {e}", err=True)
        raise typer.Exit(code=1)

def request_slack_sync_command(
    system_id: int = typer.Argument(..., help="System ID to request Slack sync for"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Request a Slack-based data collection for a disconnected system.
    """
    client = OhladClient(api_url=api_url)
    try:
        client.request_slack_sync(system_id)
        typer.echo(f"Slack sync request initiated for system {system_id}")
    except Exception as e:
        typer.echo(f"Request failed: {e}", err=True)
        raise typer.Exit(code=1)
