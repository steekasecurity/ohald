import pytest
from django.test import override_settings
from unittest.mock import MagicMock, patch
from apps.reviews.services.llm.analyst_reasoning import AIAnalystService

@pytest.mark.django_db
class TestAIAnalystService:
    """
    Tests for Phase 15.2: AI Analyst Reasoning.
    """

    @override_settings(AI_PROVIDER="gemini")
    @patch('apps.reviews.services.llm.analyst_reasoning.AIAnalystService._create_model')
    def test_ask_generates_response_from_context(self, mock_create_model, system_factory, campaign_factory):
        # 1. Setup Data
        org_id = "4a9310b7-a9ea-4d97-be9e-c6dee0f9a7dc"
        system_factory.create(name="AWS", organization_id=org_id)
        # Ensure status is ACTIVE
        campaign_factory.create(name="Q2 Audit", organization_id=org_id, status='ACTIVE')
        
        # Mock AI Response
        mock_model = MagicMock()
        mock_response = MagicMock()
        mock_response.text = "You have 1 active campaign and 1 system integrated."
        mock_model.generate_content.return_value = mock_response
        mock_create_model.return_value = mock_model

        # 2. Act
        service = AIAnalystService()
        answer = service.ask("What is my current status?", org_id)

        # 3. Assertions
        assert "1 active campaign" in answer
        assert mock_model.generate_content.called
        # Check that context was gathered
        args, _ = mock_model.generate_content.call_args
        prompt = args[0]
        # Check for campaign name in the JSON dump within the prompt
        assert "Q2 Audit" in prompt or "active_campaign_count\": 1" in prompt
        assert "AWS" in prompt
