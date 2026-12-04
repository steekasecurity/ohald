import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from apps.reviews.models import Recommendation

@pytest.mark.django_db
class TestBatchActions:
    """
    Tests for Phase 3.2: Management Fatigue (Batch Actions).
    """

    def test_approve_verified_only_affects_low_risk(self, user_factory, campaign_factory, recommendation_factory):
        import uuid
        org_id = uuid.uuid4()
        api_client = APIClient()
        reviewer = user_factory.create(role='COMPANY_ADMIN', organization_id=org_id)
        api_client.force_authenticate(user=reviewer)
        
        campaign = campaign_factory.create(organization_id=org_id)
        
        # Low risk finding
        rec_ok = recommendation_factory.create(
            campaign=campaign,
            reviewer=reviewer,
            ai_action='APPROVE',
            status='PENDING'
        )
        
        # High risk finding (Revocation)
        rec_revoke = recommendation_factory.create(
            campaign=campaign,
            reviewer=reviewer,
            ai_action='REVOKE',
            status='PENDING'
        )

        # 2. Act: Call batch approval for verified items
        url = reverse('recommendation-batch-approve-verified')
        response = api_client.post(url, {'campaign_id': campaign.id})
        
        assert response.status_code == status.HTTP_200_OK
        
        # 3. Assertions
        rec_ok.refresh_from_db()
        rec_revoke.refresh_from_db()
        
        # Verified should be approved
        assert rec_ok.status == 'APPROVED_MANUAL'
        
        # Revocation mandate MUST remain pending for manual review (Security Gate)
        assert rec_revoke.status == 'PENDING'
        assert response.data['approved_count'] == 1
        assert response.data['remaining_exceptions'] == 1
