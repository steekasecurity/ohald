import pytest
import uuid
from unittest.mock import patch, MagicMock
from apps.systems.models import System
from apps.systems.services.connector_factory import ConnectorFactory
from apps.core.context import set_current_organization_id, clear_current_organization_id

@pytest.mark.django_db
class TestAdaptiveProvisioning:
    """
    Tests for Phase 2: Adaptive Provisioning Strategy Pattern.
    """

    def test_direct_provisioning_strategy(self, system_factory):
        org_id = str(uuid.uuid4())
        set_current_organization_id(org_id)

        try:
            # Create a System configured for DIRECT provisioning
            system = system_factory.create(
                name="Salesforce Direct",
                status=System.SystemStatus.ACTIVE,
                config={
                    "provisioning_strategy": "DIRECT"
                },
                organization_id=org_id
            )

            connector = ConnectorFactory.get_connector(system)

            with patch.object(connector, '_execute_direct_provisioning') as mock_direct_provision, \
                 patch.object(connector, '_execute_direct_revocation') as mock_direct_revoke:
                
                mock_direct_provision.return_value = {"status": "success"}
                mock_direct_revoke.return_value = {"status": "success"}

                # Act & Assert
                res_provision = connector.provision_access("user@company.com", "AdminRole")
                assert res_provision["status"] == "success"
                mock_direct_provision.assert_called_once_with("user@company.com", "AdminRole")

                res_revoke = connector.revoke_access("user@company.com", "AdminRole")
                assert res_revoke["status"] == "success"
                mock_direct_revoke.assert_called_once_with("user@company.com", "AdminRole")

        finally:
            clear_current_organization_id()

    def test_idp_mapped_provisioning_strategy(self, system_factory):
        org_id = str(uuid.uuid4())
        set_current_organization_id(org_id)

        try:
            # 1. Setup IDP System (Okta)
            idp_system = system_factory.create(
                name="Okta Central Directory",
                status=System.SystemStatus.ACTIVE,
                organization_id=org_id
            )

            # 2. Setup SaaS System (Gong) mapped to Okta group
            saas_system = system_factory.create(
                name="Gong Indirect",
                status=System.SystemStatus.ACTIVE,
                config={
                    "provisioning_strategy": "IDP_MAPPED",
                    "mapped_idp_system_id": idp_system.id,
                    "mapped_idp_group_name": "Gong-Admins-Okta-Group"
                },
                organization_id=org_id
            )

            saas_connector = ConnectorFactory.get_connector(saas_system)

            # Mock out the ConnectorFactory retrieval for the IDP to assert delegation
            idp_connector_mock = MagicMock()
            idp_connector_mock.provision_access.return_value = {"status": "success", "idp_delegated": True}
            idp_connector_mock.revoke_access.return_value = {"status": "success", "idp_delegated": True}

            with patch('apps.systems.services.connector_factory.ConnectorFactory.get_connector') as mock_factory:
                # First factory call gets the saas connector (not mocked by patch because we already resolved it above)
                # Subsequent calls return our mock IDP connector
                mock_factory.return_value = idp_connector_mock

                # 3. Act - Provisioning
                res_provision = saas_connector.provision_access("user@company.com", "DirectGongRole")

                # 4. Assertions - Provisioning
                assert res_provision["status"] == "success"
                assert res_provision.get("idp_delegated") is True
                # Assert it was delegated to the IDP connector with the mapped group name
                idp_connector_mock.provision_access.assert_called_once_with("user@company.com", "Gong-Admins-Okta-Group")

                # 5. Act - Revocation
                res_revoke = saas_connector.revoke_access("user@company.com", "DirectGongRole")

                # 6. Assertions - Revocation
                assert res_revoke["status"] == "success"
                assert res_revoke.get("idp_delegated") is True
                idp_connector_mock.revoke_access.assert_called_once_with("user@company.com", "Gong-Admins-Okta-Group")

        finally:
            clear_current_organization_id()
