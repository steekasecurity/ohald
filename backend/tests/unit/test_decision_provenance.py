import pytest
from django.test import override_settings
from unittest.mock import patch, MagicMock
from apps.reviews.services.ai_review_service import AiReviewService
from ..factories import CampaignFactory, SystemFactory, UserFactory
from apps.reviews.models import Recommendation

@pytest.mark.django_db
class TestDecisionProvenance:

    @override_settings(AI_PROVIDER="gemini")
    @patch('apps.reviews.services.ai_review_service.VertexGEMINIReviewer')
    def test_conduct_access_review_stores_matching_evidence(self, mock_reviewer_cls):
        campaign = CampaignFactory()
        system = SystemFactory()
        user = UserFactory(email="testuser@example.com")
        extracted_data = [{'email': 'testuser@example.com', 'role': 'admin'}]
        hris_data = [{'email': 'testuser@example.com', 'status': 'Terminated', 'employee_id': 'EMP123'}]

        mock_reviewer = MagicMock()
        mock_reviewer_cls.return_value = mock_reviewer
        # AI reviewer returns something
        mock_reviewer.generate_recommendations.return_value = []

        service = AiReviewService()
        service.conduct_access_review(campaign.id, system.id, extracted_data, hris_data)

        assert Recommendation.objects.count() == 1
        rec = Recommendation.objects.first()
        assert rec.ai_action == 'REVOKE'
        assert rec.matching_evidence is not None
        assert rec.matching_evidence['hris_status'] == 'terminated'
        assert rec.matching_evidence['source'] == 'deterministic'
        assert rec.matching_evidence['reason'] == 'terminated_user'

    @override_settings(AI_PROVIDER="gemini")
    @patch('apps.reviews.services.ai_review_service.VertexGEMINIReviewer')
    def test_conduct_access_review_stores_ai_evidence(self, mock_reviewer_cls):
        campaign = CampaignFactory()
        system = SystemFactory()
        user = UserFactory(email="aiuser@example.com")
        # No match in deterministic (active user)
        extracted_data = [{'email': 'aiuser@example.com', 'role': 'admin'}]
        hris_data = [{'email': 'aiuser@example.com', 'status': 'Active', 'department': 'Sales'}]

        mock_reviewer = MagicMock()
        mock_reviewer_cls.return_value = mock_reviewer
        # AI reviewer returns recommendation with evidence
        mock_reviewer.generate_recommendations.return_value = [
            {
                'email': 'aiuser@example.com',
                'access_level': 'admin',
                'ai_action': 'DOWNGRADE',
                'ai_citation': 'Sales user with Admin access',
                'matching_evidence': {
                    'source': 'ai',
                    'confidence_score': 0.9,
                    'attributes_matched': ['department', 'role'],
                    'reasoning_steps': ['User is in Sales', 'System role is Admin', 'Sales should not have Admin']
                }
            }
        ]

        service = AiReviewService()
        service.conduct_access_review(campaign.id, system.id, extracted_data, hris_data)

        rec = Recommendation.objects.get(user=user)
        # If deterministic returned APPROVE, it will be APPROVE.
        # We want it to be DOWNGRADE from AI if deterministic is just APPROVE.
        assert rec.ai_action == 'DOWNGRADE'
        assert rec.matching_evidence['source'] == 'ai'
        assert rec.matching_evidence['confidence_score'] == 0.9
