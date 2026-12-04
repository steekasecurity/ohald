import typer
import json
from pathlib import Path
from typing import Optional
from ohlad.client import OhladClient

def list_systems_command(
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    List all configured systems with their IDs.
    """
    client = OhladClient(api_url=api_url)
    try:
        systems = client.get_systems()
        if not systems:
            typer.echo("No systems found.")
            return

        # Simple table output
        typer.echo(f"{'ID':<5} {'Name':<30} {'Type':<10} {'Connector':<15} {'Status':<10}")
        typer.echo("-" * 75)
        for sys in systems:
            typer.echo(f"{sys['id']:<5} {sys['name']:<30} {sys['type']:<10} {sys.get('connector_type', 'N/A'):<15} {sys['status']:<10}")
            
    except Exception as e:
        typer.echo(f"Failed to list systems: {e}", err=True)
        raise typer.Exit(code=1)

def create_system_command(
    name: str = typer.Option(..., help="System Name"),
    type: str = typer.Option(..., help="System Type (SAAS, HRIS, CSV)"),
    connector: str = typer.Option(..., help="Connector Type (AWS, GCP, GOOGLE_WORKSPACE, DISCONNECTED)"),
    credentials: Optional[str] = typer.Option(None, help="JSON Credentials string"),
    credentials_file: Optional[Path] = typer.Option(None, help="Path to JSON credentials file"),
    is_truth: bool = typer.Option(False, help="Is Source of Truth (HRIS)"),
    account_id: Optional[str] = typer.Option(None, help="Account ID (e.g. AWS Account ID)"),
    use_orgs: bool = typer.Option(False, help="Use Organizations for multi-account discovery"),
    owner_email: Optional[str] = typer.Option(None, help="Email of the system owner (for Slack DMs)"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Create a new System.
    """
    if credentials_file:
        try:
            credentials = credentials_file.read_text()
        except Exception as e:
            typer.echo(f"Failed to read credentials file: {e}", err=True)
            raise typer.Exit(code=1)
    
    if not credentials and connector != "DISCONNECTED":
        credentials = typer.prompt("Enter JSON credentials", hide_input=True)
    
    if not credentials:
        credentials = "{}"

    # Validate JSON
    try:
        json.loads(credentials)
    except json.JSONDecodeError:
        typer.echo("Invalid JSON credentials provided.", err=True)
        raise typer.Exit(code=1)

    client = OhladClient(api_url=api_url)
    config = {"use_organizations": use_orgs}
    try:
        system = client.create_system(
            name=name, 
            type=type, 
            connector_type=connector, 
            credentials=credentials, 
            is_truth=is_truth, 
            account_id=account_id, 
            config=config, 
            owner_email=owner_email
        )
        typer.echo(f"System created successfully: ID {system['id']} ({system['name']})")
    except Exception as e:
        typer.echo(f"Failed to create system: {e}", err=True)
        raise typer.Exit(code=1)

def add_account_command(
    system_id: int = typer.Option(..., help="System ID"),
    account_id: str = typer.Option(..., help="External Account ID"),
    name: str = typer.Option(..., help="Friendly Name for the account"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Register a specific account within a system.
    """
    client = OhladClient(api_url=api_url)
    try:
        account = client.add_account(system_id, account_id, name)
        typer.echo(f"Account registered successfully: {account['name']} ({account['account_id']})")
    except Exception as e:
        typer.echo(f"Failed to add account: {e}", err=True)
        raise typer.Exit(code=1)

def delete_system_command(
    system_id: int = typer.Argument(..., help="ID of the system to delete"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Permanently delete a system and its associated accounts.
    """
    client = OhladClient(api_url=api_url)
    if typer.confirm(f"Are you sure you want to delete system {system_id}?"):
        try:
            success = client.delete_system(system_id)
            if success:
                typer.echo(f"System {system_id} deleted successfully.")
            else:
                typer.echo(f"Failed to delete system {system_id}.", err=True)
        except Exception as e:
            typer.echo(f"Error: {e}", err=True)
            raise typer.Exit(code=1)

def disable_system_command(
    system_id: int = typer.Argument(..., help="ID of the system to disable"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Disable a system (sets status to INACTIVE).
    """
    client = OhladClient(api_url=api_url)
    try:
        system = client.update_system_status(system_id, "INACTIVE")
        typer.echo(f"System {system_id} ({system['name']}) is now INACTIVE.")
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)

def enable_system_command(
    system_id: int = typer.Argument(..., help="ID of the system to enable"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Enable a system (sets status to ACTIVE).
    """
    client = OhladClient(api_url=api_url)
    try:
        system = client.update_system_status(system_id, "ACTIVE")
        typer.echo(f"System {system_id} ({system['name']}) is now ACTIVE.")
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)

def delete_account_command(
    account_id: int = typer.Argument(..., help="Database ID of the account to delete"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Permanently delete an account record.
    """
    client = OhladClient(api_url=api_url)
    if typer.confirm(f"Are you sure you want to delete account record {account_id}?"):
        try:
            success = client.delete_account(account_id)
            if success:
                typer.echo(f"Account {account_id} deleted successfully.")
            else:
                typer.echo(f"Failed to delete account {account_id}.", err=True)
        except Exception as e:
            typer.echo(f"Error: {e}", err=True)
            raise typer.Exit(code=1)
