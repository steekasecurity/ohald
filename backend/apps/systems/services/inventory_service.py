import csv
from django.db import transaction
from ..models import System
from apps.audit.services import AuditService

class SystemInventoryService:

    @transaction.atomic
    def process_bulk_inventory_upload(self, file_obj, admin_user):
        reader = csv.DictReader(file_obj)
        for row in reader:
            # Assuming CSV columns are 'System Name' and 'Owner Email'
            system_name = row.get('System Name')
            owner_email = row.get('Owner Email')

            if not system_name or not owner_email:
                # Or raise a validation error
                continue

            system, created = System.objects.update_or_create(
                name=system_name,
                defaults={
                    'connection_method': System.ConnectionMethod.MANUAL_UPLOAD,
                    'system_owner_email': owner_email,
                }
            )
        
        # Audit log
        AuditService.log(
            actor=admin_user,
            event_type='inventory_uploaded',
            target=admin_user,
            metadata={'filename': getattr(file_obj, 'name', 'inventory.csv')}
        )

    def resolve_slack_ids(self):
        # TODO: Implement Slack ID resolution
        pass
