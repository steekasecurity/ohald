import typer
from typing import List, Optional

from ohlad.client import OhladClient


def start_review_command(
    name: Optional[str] = typer.Argument(None, help="Name of the review campaign"),
    name_opt: Optional[str] = typer.Option(None, "--name", help="Name of the review campaign"),
    system_ids: Optional[List[int]] = typer.Option(
        None, "--system", "-s", help="System IDs to include in the review"
    ),
    system_ids_csv: Optional[str] = typer.Option(
        None, "--system-ids", help="Comma-separated System IDs (e.g. '1,2,3')"
    ),
    scope: str = typer.Option(
        "ALL_ACCESS",
        "--scope",
        help="Review scope: ALL_ACCESS or PRIVILEGED_ONLY (admins & service accounts)",
    ),
    all_systems: bool = typer.Option(
        False, "--all", help="Include all active systems in the organization"
    ),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """Start a full or privileged-only access review campaign."""
    campaign_name = name or name_opt
    if not campaign_name:
        typer.echo("Error: Campaign name is required.", err=True)
        raise typer.Exit(code=1)

    client = OhladClient(api_url=api_url)
    final_system_ids: List[int] = list(system_ids or [])
    if system_ids_csv:
        for tok in system_ids_csv.split(","):
            tok = tok.strip()
            if tok:
                final_system_ids.append(int(tok))

    if all_systems:
        try:
            systems = client.get_systems()
            final_system_ids = [
                sys["id"]
                for sys in systems
                if sys["status"] == "ACTIVE" and not sys.get("is_system_of_truth")
            ]
            if not final_system_ids:
                typer.echo("Error: No active target systems found to review.", err=True)
                raise typer.Exit(code=1)
        except Exception as e:
            typer.echo(f"Failed to discover systems: {e}", err=True)
            raise typer.Exit(code=1)

    if not final_system_ids:
        typer.echo("Error: Specify system IDs (-s / --system-ids) or use --all.", err=True)
        raise typer.Exit(code=1)

    normalized_scope = (
        "PRIVILEGED_ONLY"
        if scope.strip().upper() in ("PRIVILEGED", "PRIVILEGED_ONLY")
        else "ALL_ACCESS"
    )

    try:
        campaign = client.start_review(
            campaign_name, final_system_ids, review_scope=normalized_scope
        )
        typer.echo(
            f"Review campaign '{campaign['name']}' started (ID: {campaign['id']}, Scope: {normalized_scope})"
        )
    except Exception as e:
        typer.echo(f"Failed to start review: {e}", err=True)
        raise typer.Exit(code=1)
