import pytest
from unittest.mock import MagicMock, patch
from apps.systems.services.sync_service import SyncService
from apps.systems.models import System, SystemSyncRequest

@pytest.mark.django_db
class TestHybridConnectorFallback:
    """
    Tests for Phase 5.3: Hybrid Connector Fallback.
    """

    @patch('apps.systems.services.sync_service.CONNECTOR_REGISTRY')
    @patch('apps.systems.services.sync_service.SystemSyncService.initiate_request')
    def test_sync_failure_triggers_slack_fallback(self, mock_initiate, mock_registry, system_factory):
        # 1. Setup: A system with an API connector that will fail
        system = system_factory.create(name="Failing API System", connector_type="AWS")
        
        mock_connector_class = MagicMock()
        mock_connector_instance = mock_connector_class.return_value
        mock_connector_instance.sync.side_effect = Exception("API Credentials Expired")
        
        mock_registry.get.return_value = mock_connector_class

        # 2. Act: Trigger sync
        service = SyncService()
        service.sync_system(system.id)

        # 3. Assert: Fallback to Slack was triggered
        assert mock_initiate.called
        # First arg is system id, second is requester
        args, _ = mock_initiate.call_args
        assert args[0] == system.id

    @patch('apps.systems.services.sync_service.CONNECTOR_REGISTRY')
    @patch('apps.systems.services.sync_service.SystemSyncService.initiate_request')
    def test_unsupported_connector_triggers_slack_fallback(self, mock_initiate, mock_registry, system_factory):
        # 1. Setup: A system with NO registered connector
        system = system_factory.create(name="Mystery System", connector_type="UNKNOWN")
        mock_registry.get.return_value = None

        # 2. Act
        service = SyncService()
        service.sync_system(system.id)

        # 3. Assert: Fallback to Slack was triggered
        assert mock_initiate.called
