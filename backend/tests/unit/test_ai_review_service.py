import pytest
from django.test import override_settings
from unittest.mock import patch, MagicMock
from apps.reviews.services.ai_review_service import AiReviewService
from ..factories import CampaignFactory, SystemFactory, UserFactory

@pytest.mark.django_db
class TestAiReviewService:

    @override_settings(AI_PROVIDER="gemini")
    @patch('apps.reviews.services.ai_review_service.VertexGEMINIReviewer')
    def test_conduct_access_review(self, mock_reviewer_cls):
        campaign = CampaignFactory()
        system = SystemFactory()
        user = UserFactory(email="testuser@example.com")
        extracted_data = [{'username': 'testuser', 'user_id': str(user.id)}]
        hris_data = [{'email': 'testuser@example.com', 'status': 'Active'}]

        mock_reviewer = MagicMock()
        mock_reviewer_cls.return_value = mock_reviewer
        mock_reviewer.generate_recommendations.return_value = [
            {
                'email': "testuser@example.com",
                'access_level': 'admin',
                'ai_action': 'REVOKE',
                'ai_citation': 'Inactive for 90 days'
            }
        ]

        service = AiReviewService()
        service.conduct_access_review(campaign.id, system.id, extracted_data, hris_data)

        from apps.reviews.models import Recommendation
        assert Recommendation.objects.count() == 1
        rec = Recommendation.objects.first()
        assert rec.campaign == campaign
        assert rec.user == user
        assert rec.ai_action == 'REVOKE'
