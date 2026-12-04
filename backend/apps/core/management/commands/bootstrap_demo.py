"""Django management command seeding a complete interactive Steeka Security demo environment."""

from django.core.management.base import BaseCommand

from apps.core.services.demo_reviews_seed import seed_demo_reviews_and_policies
from apps.core.services.demo_systems_seed import DEMO_PASSWORD, seed_demo_systems_and_users


class Command(BaseCommand):
    """Management command to seed the interactive Steeka Security demo."""

    help = "Seeds an interactive demo environment for evaluating Ohlad."

    def handle(self, *args, **options) -> None:
        ctx = seed_demo_systems_and_users()
        seed_demo_reviews_and_policies(ctx)
        self.stdout.write(self.style.SUCCESS(f"Demo ready: {ctx['org'].name}"))
        self.stdout.write(f"  Admin Login   : admin@steekasecurity.demo   / {DEMO_PASSWORD}")
        self.stdout.write(f"  Analyst Login : analyst@steekasecurity.demo / {DEMO_PASSWORD}")
