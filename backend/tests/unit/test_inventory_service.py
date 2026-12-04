import pytest
from unittest.mock import patch
import io
from apps.systems.services.inventory_service import SystemInventoryService
from ..factories import UserFactory

@pytest.mark.django_db
class TestSystemInventoryService:

    @patch('apps.systems.services.inventory_service.AuditService')
    def test_process_bulk_inventory_upload(self, mock_audit_service):
        user = UserFactory()
        csv_data = "System Name,Owner Email\nSystem A,owner@example.com\nSystem B,owner2@example.com"
        file = io.StringIO(csv_data)
        file.name = 'test.csv'

        service = SystemInventoryService()
        service.process_bulk_inventory_upload(file, user)

        assert mock_audit_service.log.called
        from apps.systems.models import System
        assert System.objects.count() == 2
        assert System.objects.filter(name='System A').exists()
