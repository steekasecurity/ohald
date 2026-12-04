"""Standalone wrapper invoking `python manage.py bootstrap_demo`."""

import os
from pathlib import Path
import sys

import django

BACKEND_PATH = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_PATH))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.core.management import call_command  # noqa: E402


def run_demo_bootstrap() -> None:
    """Delegate demo seeding to the built-in `bootstrap_demo` management command."""
    call_command("bootstrap_demo")


if __name__ == "__main__":
    run_demo_bootstrap()
