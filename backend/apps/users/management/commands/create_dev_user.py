"""Development-only user seeder management command."""

import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.users.models import User


class Command(BaseCommand):
    """Creates or updates a default user exclusively in DEBUG development environments."""

    help = "Creates or updates a default user for development purposes."

    def handle(self, *args, **options) -> None:
        if not getattr(settings, "DEBUG", False):
            raise CommandError("create_dev_user is disabled when DEBUG=False.")

        email = os.environ.get("DEV_USER_EMAIL", "admin@example.com")
        password = os.environ.get("DEV_USER_PASSWORD", "password123")

        user, created = User.objects.get_or_create(
            email=email,
            defaults={"name": "Admin User", "role": "GLOBAL_ADMIN"},
        )

        # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
        user.set_password(password)
        user.save()

        if created:
            self.stdout.write(self.style.SUCCESS(f"Successfully created development user: {email}"))
        else:
            self.stdout.write(
                self.style.WARNING(
                    f"Development user {email} already exists. Password has been reset to default."
                )
            )
