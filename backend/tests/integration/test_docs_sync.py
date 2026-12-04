import os
import re
from io import StringIO

import pytest
from django.conf import settings
from django.core.management import call_command
from typer.testing import CliRunner

from ohlad.main import app as cli_app


@pytest.mark.django_db
def test_openapi_schema_generation():
    """Ensure OpenAPI schema generates cleanly without errors."""
    output = StringIO()
    schema_tmp = "schema_test.yml"
    try:
        call_command("spectacular", file=schema_tmp, stdout=output)
        assert os.path.exists(schema_tmp)
    finally:
        if os.path.exists(schema_tmp):
            os.remove(schema_tmp)


def test_cli_descriptor_sync():
    """Verify top-level CLI commands documented in cli_capability_descriptor.md exist."""
    descriptor_path = os.path.join(settings.BASE_DIR, "..", "docs", "cli_capability_descriptor.md")
    if not os.path.exists(descriptor_path):
        pytest.skip("CLI descriptor not found")

    with open(descriptor_path, "r") as f:
        content = f.read()

    potential_commands = re.findall(r"\*\*`([a-z][a-z0-9-]+)`\*\*", content)
    runner = CliRunner()
    for cmd in set(potential_commands):
        result = runner.invoke(cli_app, [cmd, "--help"])
        assert result.exit_code == 0, f"Command '{cmd}' mentioned in docs does not exist in CLI"
