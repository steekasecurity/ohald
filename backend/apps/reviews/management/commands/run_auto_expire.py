import logging
from django.core.management.base import BaseCommand
from apps.reviews.tasks import auto_expire_access_grants

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = "Scans and automatically expires/revokes temporal access grants that have reached their expiration time."

    def add_arguments(self, parser):
        parser.add_argument(
            '--async-mode',
            action='store_true',
            help='Run the auto-expiration task asynchronously via Celery.',
        )

    def handle(self, *args, **options):
        if options['async_mode']:
            self.stdout.write(self.style.WARNING("Dispatching auto-expiration task to Celery queue..."))
            result = auto_expire_access_grants.delay()
            self.stdout.write(self.style.SUCCESS(f"Task successfully queued with ID: {result.id}"))
        else:
            self.stdout.write(self.style.WARNING("Running auto-expiration task synchronously..."))
            revoked_count = auto_expire_access_grants()
            self.stdout.write(self.style.SUCCESS(f"Successfully processed auto-expiration. Revoked {revoked_count} grants."))
