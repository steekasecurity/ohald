import pytest
from django.test import override_settings
from unittest.mock import MagicMock, patch
from apps.reviews.services.llm.sod_reviewer import SoDReviewer

@pytest.mark.django_db
class TestSoDReviewer:
    """
    Tests for Phase 10.1: AI-Assisted Segregation of Duties.
    """

    @override_settings(AI_PROVIDER="gemini")
    @patch('vertexai.generative_models.GenerativeModel.generate_content')
    def test_sod_inference_returns_violations(self, mock_generate, user_factory, campaign_factory, recommendation_factory):
        # 1. Setup
        user = user_factory.create(email="toxic.user@test.com")
        campaign = campaign_factory.create()
        
        # Access in GitHub (Developer)
        recommendation_factory.create(
            campaign=campaign, user=user, 
            access_level="Developer", 
            matching_evidence={'system_name': 'GitHub'}
        )
        # Access in AWS (Production Admin)
        recommendation_factory.create(
            campaign=campaign, user=user, 
            access_level="Admin", 
            matching_evidence={'system_name': 'AWS'}
        )
        
        # Mock AI Response
        mock_response = MagicMock()
        mock_response.text = '[{"conflict_pair": "GitHub (Dev) + AWS (Admin)", "risk_description": "User can commit and deploy without oversight.", "severity": "HIGH"}]'
        mock_generate.return_value = mock_response

        # 2. Act
        reviewer = SoDReviewer()
        violations = reviewer.infer_sod_violations(user.email, campaign.id)

        # 3. Assertions
        assert len(violations) == 1
        assert violations[0]['severity'] == 'HIGH'
        assert 'GitHub' in violations[0]['conflict_pair']
