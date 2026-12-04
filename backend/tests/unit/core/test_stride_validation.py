import pytest
import hmac
import hashlib
import base64
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from django.conf import settings

@pytest.mark.django_db
class TestSTRIDEHardening:
    """
    Validation tests for STRIDE Countermeasures (Phase 16.5).
    """

    def test_spoofing_teams_webhook_requires_valid_signature(self):
        """
        [STRIDE: Spoofing] Verify that MS Teams webhook rejects unsigned or badly signed requests.
        """
        api_client = APIClient()
        url = reverse('teams_webhook')
        
        # 1. No signature
        response = api_client.post(url, {'text': 'hello'})
        assert response.status_code == status.HTTP_403_FORBIDDEN

        # 2. Bad signature
        response = api_client.post(url, {'text': 'hello'}, HTTP_AUTHORIZATION="HMAC bad-sig")
        assert response.status_code == status.HTTP_403_FORBIDDEN

        # 3. Valid signature (using configured secret)
        with pytest.MonkeyPatch().context() as mp:
            secret = "teams-secret-123"
            mp.setattr(settings, 'TEAMS_SIGNING_SECRET', secret)
            
            body = b'{"text": "hello"}'
            hashed = hmac.new(secret.encode('utf-8'), body, hashlib.sha256)
            valid_sig = base64.b64encode(hashed.digest()).decode()
            
            response = api_client.post(
                url, body, 
                content_type='application/json',
                HTTP_AUTHORIZATION=f"HMAC {valid_sig}"
            )
            assert response.status_code == status.HTTP_200_OK

    def test_elevation_of_privilege_deprovisioning_gate(self, user_factory, recommendation_factory):
        """
        [STRIDE: Elevation of Privilege] Verify that a standard user cannot execute deprovisioning.
        """
        api_client = APIClient()
        # Create standard user
        standard_user = user_factory.create(role='COMPANY_ADMIN')
        api_client.force_authenticate(user=standard_user)
        
        rec = recommendation_factory.create(ai_action='REVOKE')
        from apps.reviews.models import PendingDeprovisioning
        pending = PendingDeprovisioning.objects.create(recommendation=rec, organization_id=standard_user.organization_id)
        
        url = reverse('deprovisioning-approve', args=[pending.id])
        response = api_client.post(url)
        
        # Standard user (even Company Admin) is blocked by IsSecurityAnalyst
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_information_disclosure_no_context_leaks_nothing(self, campaign_factory):
        """
        [STRIDE: Information Disclosure] Verify that missing org context results in empty data.
        (Reflecting the 'Default-Deny' hardening in TenantManager).
        """
        api_client = APIClient()
        campaign_factory.create(name="Ghost Campaign")
        
        # Authenticate a user WITHOUT an organization_id (unusual edge case)
        from apps.users.models import User
        user = User.objects.create_user(email="no-org@test.com", password="StrongPassword123!", name="No Org")
        api_client.force_authenticate(user=user)
        
        url = reverse('campaign-list')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.json()) == 0
