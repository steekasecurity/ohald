import typer
from ohlad.commands.auth import login_command, logout_command
from ohlad.commands.sync import sync_command, push_command, request_slack_sync_command
from ohlad.commands.review import start_review_command
from ohlad.commands.system import (
    list_systems_command, 
    create_system_command, 
    add_account_command,
    delete_system_command,
    disable_system_command,
    enable_system_command,
    delete_account_command
)
from ohlad.commands.results import results_command, non_responders_command, complete_review_command
from ohlad.commands.config import configure_org_command
from ohlad.commands.report import report_command
from ohlad.commands.verify import verify_command
from ohlad.commands.policy import policy_command
from ohlad.commands.deprovision import deprovision_command
from ohlad.commands.progress import progress_command
from ohlad.commands.ask import ask_command
from ohlad.commands.connector import connector_app
from ohlad.commands.lifecycle import import_hris_command, lifecycle_app

app = typer.Typer()

app.command(name="auth")(login_command)
app.command(name="logout")(logout_command)
app.command(name="sync")(sync_command)
app.command(name="push")(push_command)
app.command(name="request-slack-sync")(request_slack_sync_command)
app.command(name="start-review")(start_review_command)
app.command(name="list-systems")(list_systems_command)
app.command(name="create-system")(create_system_command)
app.command(name="add-account")(add_account_command)
app.command(name="delete-system")(delete_system_command)
app.command(name="disable-system")(disable_system_command)
app.command(name="enable-system")(enable_system_command)
app.command(name="delete-account")(delete_account_command)
app.command(name="results")(results_command)
app.command(name="non-responders")(non_responders_command)
app.command(name="complete-review")(complete_review_command)
app.command(name="configure-org")(configure_org_command)
app.command(name="report")(report_command)
app.command(name="verify")(verify_command)
app.command(name="policies")(policy_command)
app.command(name="deprovision")(deprovision_command)
app.command(name="progress")(progress_command)
app.command(name="ask")(ask_command)
app.command(name="import-hris")(import_hris_command)
app.add_typer(connector_app, name="connector")
app.add_typer(lifecycle_app, name="lifecycle")

if __name__ == "__main__":
    app()
