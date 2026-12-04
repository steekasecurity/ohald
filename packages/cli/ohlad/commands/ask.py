import typer
from ohlad.client import OhladClient
from rich.console import Console
from rich.markdown import Markdown

console = Console()

def ask_command(
    query: str = typer.Argument(..., help="The question to ask the AI Security Analyst"),
):
    """
    Ask the AI Security Analyst a natural language question about governance data (Phase 15.2).
    """
    client = OhladClient()
    try:
        with console.status("[bold green]Analyzing governance data..."):
            answer = client.ask_analyst(query)
        
        console.print("\n[bold cyan]AI Analyst Response:[/bold cyan]")
        console.print(Markdown(answer))
        console.print("")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(code=1)
