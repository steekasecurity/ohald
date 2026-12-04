import typer
from typing import Optional
from ohlad.client import OhladClient

def configure_org_command(
    org_id: str = typer.Argument(..., help="Organization ID (UUID)"),
    name: Optional[str] = typer.Option(None, help="Friendly name for the organization"),
    notification_channel: Optional[str] = typer.Option(None, "--notification-channel", help="Slack Channel ID for campaign updates"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Configure organization-level settings like the Slack notification channel.
    """
    client = OhladClient(api_url=api_url)
    try:
        org = client.configure_organization(org_id, name, notification_channel)
        typer.echo(f"Organization {org['id']} configured successfully.")
        if org.get('slack_notification_channel'):
            typer.echo(f"Slack Notification Channel: {org['slack_notification_channel']}")
    except Exception as e:
        typer.echo(f"Failed to configure organization: {e}", err=True)
        raise typer.Exit(code=1)
