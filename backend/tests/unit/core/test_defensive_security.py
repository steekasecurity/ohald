import pytest
from rest_framework import status
from django.urls import reverse
from unittest.mock import patch
from apps.systems.services.connectors.salesforce import SalesforceConnector
from apps.users.models import User

@pytest.mark.django_db
class TestDefensiveSecurity:
    """
    Tests to explicitly verify defensive coding practices (Phase 16.4).
    """

    def test_strong_password_validation_enforced(self, db):
        """
        Verify that users cannot be created with weak passwords (Mitigates CWE-259).
        """
        from django.core.exceptions import ValidationError
        
        with pytest.raises(ValidationError):
            User.objects.create_user(email="weak@test.com", password="123", name="Weak User")

    def test_unauthenticated_api_access_is_blocked(self, campaign_factory):
        """
        Verify that data is inaccessible without a valid JWT token.
        """
        from rest_framework.test import APIClient
        api_client = APIClient()
        
        campaign = campaign_factory.create(name="Top Secret Audit")
        url = reverse('campaign-list')
        
        response = api_client.get(url)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "Top Secret" not in str(response.content)

    @patch('apps.systems.services.connectors.salesforce.requests.get')
    def test_connector_network_timeout_handling(self, mock_get, system_factory):
        """
        Verify that external connectors handle network timeouts gracefully (Mitigates CWE-400).
        """
        import requests
        mock_get.side_effect = requests.exceptions.Timeout("Connection timed out")
        
        system = system_factory.create(
            connector_type="SALESFORCE", 
            credentials='{"access_token": "fake", "instance_url": "https://test.salesforce.com"}'
        )
        
        connector = SalesforceConnector(system)
        
        # Test connection should return False, not crash the app
        is_connected = connector.test_connection()
        assert is_connected is False

    def test_tenant_isolation_boundary(self, user_factory, campaign_factory):
        """
        Verify that a user in Org A cannot see campaigns in Org B.
        """
        from rest_framework.test import APIClient
        api_client = APIClient()
        
        org_a = "11111111-1111-1111-1111-111111111111"
        org_b = "22222222-2222-2222-2222-222222222222"
        
        # Create user in Org A (Need to ensure role is not GLOBAL_ADMIN)
        user_a = user_factory.create(organization_id=org_a, role='ANALYST')
        
        # Create campaign in Org B
        campaign_b = campaign_factory.create(organization_id=org_b, name="Org B Secret")
        
        # Authenticate as Org A user
        api_client.force_authenticate(user=user_a)
        
        url = reverse('campaign-list')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        # Must not contain Org B data
        results = response.json()
        assert len(results) == 0
