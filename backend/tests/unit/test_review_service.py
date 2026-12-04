import pytest
import uuid
from unittest.mock import patch, MagicMock
from apps.reviews.services import ReviewService
from ..factories import CampaignFactory, RecommendationFactory, UserFactory, SystemFactory, SystemUserFactory

@pytest.mark.django_db
class TestReviewService:
    def test_approve_all(self):
        campaign = CampaignFactory()
        RecommendationFactory.create_batch(3, campaign=campaign, status='PENDING')
        service = ReviewService()
        service.approve_all(campaign)
        assert all(rec.status == 'APPROVED_AI' for rec in campaign.recommendation_set.all())

    def test_create_recommendation(self):
        service = ReviewService()
        campaign = CampaignFactory()
        user = UserFactory()
        recommendation = service.create_recommendation(campaign=campaign, user=user, access_level='read', ai_action='GRANT')
        assert recommendation.campaign == campaign
        assert recommendation.user == user

    @patch('apps.reviews.services.review_service.SyncService')
    @patch('apps.reviews.services.review_service.AiReviewService')
    def test_start_review_success(self, mock_ai_service, mock_sync_service):
        # Setup HRIS
        hris = SystemFactory(is_system_of_truth=True, status='ACTIVE')
        SystemUserFactory(system=hris)
        
        # Setup Target System
        target = SystemFactory(status='ACTIVE', connector_type='AWS')
        SystemUserFactory(system=target)
        
        service = ReviewService()
        campaign = service.start_review("Test Campaign", [target.id], None)
        
        assert campaign.name == "Test Campaign"
        assert campaign.target_systems.count() == 1
        
        # Verify Sync called for both
        assert mock_sync_service.return_value.sync_system.call_count == 2 # HRIS + Target
        
        # Verify AI called
        assert mock_ai_service.return_value.conduct_access_review.called

    def test_start_review_no_hris(self):
        service = ReviewService()
        # No HRIS created
        
        with pytest.raises(Exception, match="No active System is marked as Source of Truth"):
            service.start_review("Test Campaign", [], None)

    def test_start_review_tenant_isolation_hris(self):
        """
        REPRODUCTION: Test that an HRIS in Organization A does not cause a 
        MultipleObjectsReturned error in Organization B.
        """
        org_a = uuid.uuid4()
        org_b = uuid.uuid4()
        
        # HRIS for Org A
        SystemFactory(is_system_of_truth=True, status='ACTIVE', organization_id=org_a, name="HRIS A")
        
        # HRIS for Org B
        SystemFactory(is_system_of_truth=True, status='ACTIVE', organization_id=org_b, name="HRIS B")
        
        user_b = UserFactory(organization_id=org_b)
        service = ReviewService()
        
        # This should NOT raise MultipleObjectsReturned if isolation is working
        # (It will currently fail because start_review doesn't set context or filter by org)
        try:
            service.start_review("Org B Campaign", [], user_b)
        except Exception as e:
            if "Multiple systems marked as Source of Truth" in str(e):
                pytest.fail(f"Tenant Leakage! Found HRIS from multiple orgs: {e}")
            raise e
