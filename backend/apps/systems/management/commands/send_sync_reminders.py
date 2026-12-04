from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from apps.systems.models import SystemSyncRequest
from apps.systems.services.sync_service import SystemSyncService
import logging

class Command(BaseCommand):
    help = 'Sends reminders for pending system sync requests.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Starting sync reminders process...'))
        
        pending_requests = SystemSyncRequest.objects.filter(
            status=SystemSyncRequest.Status.PENDING
        )
        
        service = SystemSyncService()
        count = 0
        
        # 24 hours cooldown
        reminder_threshold = timezone.now() - timedelta(hours=24)
        
        for request in pending_requests:
            # Check if created_at is older than 24h OR last_reminded_at is older than 24h
            last_action_time = request.last_reminded_at or request.created_at
            
            if last_action_time < reminder_threshold:
                try:
                    self.stdout.write(f"Sending reminder for request {request.id}...")
                    service.send_reminder(request.id)
                    count += 1
                    self.stdout.write(self.style.SUCCESS(f"Reminder sent for request {request.id}."))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"Failed to send reminder for request {request.id}: {e}"))
            else:
                pass

        self.stdout.write(self.style.SUCCESS(f'Successfully processed reminders. Sent {count} reminders.'))
