import pytest
from unittest.mock import patch, MagicMock
from apps.systems.services.sync_service import SyncService
from ..factories import SystemFactory

@pytest.mark.django_db
class TestSyncService:

    @patch('apps.systems.services.sync_service.CONNECTOR_REGISTRY')
    def test_sync_system(self, mock_registry):
        system = SystemFactory(type='SAAS', connector_type='AZURE_AD')
        mock_connector_class = MagicMock()
        mock_registry.get.return_value = mock_connector_class
        mock_connector = MagicMock()
        mock_connector.system = system
        mock_connector.sync.return_value = {'users_synced': 1}
        mock_connector.discover.return_value = []
        mock_connector_class.return_value = mock_connector

        service = SyncService()
        service.sync_system(system.id)

        mock_connector_class.assert_called_once_with(system)
        assert mock_connector.sync.called
        assert mock_connector.discover.called
