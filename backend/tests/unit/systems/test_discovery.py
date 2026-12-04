import pytest
from unittest.mock import MagicMock, patch
from apps.systems.services.sync_service import SyncService
from apps.systems.models import System, DiscoveredSystem

@pytest.mark.django_db
class TestDiscoveryEngine:
    """
    Tests for Phase 18.3: Discovery Engine Lite.
    """

    @patch('apps.systems.services.connectors.aws.AWSConnector.sync')
    @patch('apps.systems.services.connectors.aws.AWSConnector.discover')
    def test_aws_discovery_stages_new_accounts(self, mock_discover, mock_sync, system_factory):
        # 1. Setup: AWS Hub System
        from apps.core.context import set_current_organization_id, clear_current_organization_id
        import uuid
        org_id = uuid.uuid4()
        set_current_organization_id(org_id)
        
        try:
            hub = system_factory.create(name="AWS Hub", connector_type="AWS", external_id="HUB-123", organization_id=org_id)
            
            # Mock finding 2 accounts (one existing, one new)
            mock_discover.return_value = [
                {'name': 'Hub Account', 'external_id': 'HUB-123', 'type': 'AWS_ACCOUNT'}, # Existing
                {'name': 'Shadow Account', 'external_id': 'SHADOW-456', 'type': 'AWS_ACCOUNT'} # New
            ]
            mock_sync.return_value = {'status': 'success'}

            # 2. Act
            service = SyncService()
            service.sync_system(hub.id)

            # 3. Assertions
            # Should only stage the shadow account
            discovered = DiscoveredSystem.objects.filter(source_hub=hub)
            assert discovered.count() == 1
            assert discovered.first().external_id == "SHADOW-456"
        finally:
            clear_current_organization_id()

    @patch('apps.systems.services.connectors.gcp.GCPConnector.sync')
    @patch('apps.systems.services.connectors.gcp.GCPConnector.discover')
    def test_gcp_discovery_avoids_duplicate_alerts(self, mock_discover, mock_sync, system_factory):
        from apps.core.context import set_current_organization_id, clear_current_organization_id
        import uuid
        org_id = uuid.uuid4()
        set_current_organization_id(org_id)
        
        try:
            hub = system_factory.create(name="GCP Hub", connector_type="GCP", organization_id=org_id)
            
            # Pre-create a discovered record
            DiscoveredSystem.objects.create(
                organization_id=org_id,
                name="Already Found",
                external_id="OLD-123",
                system_type="GCP_PROJECT",
                source_hub=hub
            )
            
            mock_discover.return_value = [{'name': 'Already Found', 'external_id': 'OLD-123', 'type': 'GCP_PROJECT'}]
            mock_sync.return_value = {'status': 'success'}

            # Act
            service = SyncService()
            service.sync_system(hub.id)

            # Assert: No new record created
            assert DiscoveredSystem.objects.filter(source_hub=hub).count() == 1
        finally:
            clear_current_organization_id()
