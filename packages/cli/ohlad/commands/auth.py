import typer
from typing import Optional
from ohlad.client import OhladClient

def login_command(
    api_url: str = typer.Option("http://localhost:8000", help="API URL"),
    email: str = typer.Option(..., prompt=True, help="User email"),
    password: Optional[str] = typer.Option(None, help="User password (prompts securely if omitted)"),
):
    """
    Login to the Ohlad API.
    """
    if not password:
        password = typer.prompt("Password", hide_input=True)
    client = OhladClient(api_url=api_url)
    try:
        user = client.login(email, password, api_url)
        typer.echo(f"Successfully logged in as {user.get('email')}")
    except Exception as e:
        typer.echo(f"Login failed: {e}", err=True)
        raise typer.Exit(code=1)

def logout_command():
    """
    Logout from the Ohlad API (clears local token).
    """
    client = OhladClient()
    client.logout()
    typer.echo("Logged out.")
