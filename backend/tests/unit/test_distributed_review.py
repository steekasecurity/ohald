import pytest
from unittest.mock import patch, MagicMock
from apps.reviews.services import ReviewService
from apps.reviews.models import Recommendation
from apps.users.models import User
from ..factories import CampaignFactory, RecommendationFactory, UserFactory, SystemFactory, SystemUserFactory

@pytest.mark.django_db
class TestDistributedReview:
    @patch('apps.reviews.services.review_service.SyncService')
    @patch('apps.reviews.services.review_service.AiReviewService')
    def test_start_review_assigns_manager_as_reviewer(self, mock_ai_service, mock_sync_service):
        # Setup HRIS
        hris = SystemFactory(is_system_of_truth=True, status='ACTIVE')
        
        manager = UserFactory(email='manager@example.com')
        employee_user = UserFactory(email='employee@example.com')
        
        # HRIS record for employee with manager info in raw_data
        SystemUserFactory(
            system=hris, 
            email='employee@example.com',
            raw_data={'manager_email': 'manager@example.com'}
        )
        
        # Setup Target System
        target = SystemFactory(status='ACTIVE')
        SystemUserFactory(system=target, email='employee@example.com')
        
        # Mock AI service to create a recommendation when called
        def mock_conduct_access_review(campaign_id, system_id, extracted_data, hris_data):
            Recommendation.objects.create(
                campaign_id=campaign_id,
                user=employee_user,
                access_level='admin',
                ai_action='REVOKE',
                ai_citation='Test'
            )
        
        mock_ai_service.return_value.conduct_access_review.side_effect = mock_conduct_access_review
        
        requester = UserFactory(email='requester@example.com')
        service = ReviewService()
        campaign = service.start_review("Distributed Campaign", [target.id], requester)
        
        # Verify recommendation has the manager as reviewer
        recommendation = Recommendation.objects.get(campaign=campaign, user=employee_user)
        assert recommendation.reviewer == manager

    @patch('apps.reviews.services.review_service.SyncService')
    @patch('apps.reviews.services.review_service.AiReviewService')
    def test_start_review_fallback_to_requester(self, mock_ai_service, mock_sync_service):
        # Setup HRIS
        hris = SystemFactory(is_system_of_truth=True, status='ACTIVE')
        employee_user = UserFactory(email='employee@example.com')
        
        # HRIS record for employee with NO manager info
        SystemUserFactory(
            system=hris, 
            email='employee@example.com',
            raw_data={}
        )
        
        # Setup Target System
        target = SystemFactory(status='ACTIVE')
        SystemUserFactory(system=target, email='employee@example.com')
        
        # Mock AI service
        def mock_conduct_access_review(campaign_id, system_id, extracted_data, hris_data):
            Recommendation.objects.create(
                campaign_id=campaign_id,
                user=employee_user,
                access_level='admin',
                ai_action='REVOKE',
                ai_citation='Test'
            )
        
        mock_ai_service.return_value.conduct_access_review.side_effect = mock_conduct_access_review
        
        requester = UserFactory(email='requester@example.com')
        service = ReviewService()
        campaign = service.start_review("Distributed Campaign", [target.id], requester)
        
        # Verify recommendation has the requester as reviewer
        recommendation = Recommendation.objects.get(campaign=campaign, user=employee_user)
        assert recommendation.reviewer == requester
