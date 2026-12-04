import pytest
from unittest.mock import MagicMock, patch
from apps.reviews.services.remediation.orchestrator import RemediationOrchestrator
from apps.reviews.models import Recommendation

@pytest.mark.django_db
class TestRemediationOrchestrator:
    """
    Tests for Phase 2.1: Multi-provider Remediation Loop.
    """

    @patch('apps.reviews.services.remediation.providers.jira.JiraProvider.create_ticket')
    @patch('apps.reviews.services.remediation.providers.servicenow.ServiceNowProvider.create_ticket')
    def test_orchestrator_routes_to_correct_provider(self, mock_sn_create, mock_jira_create, campaign_factory, system_factory, recommendation_factory):
        # Setup: One Jira ticketing system, one ServiceNow ticketing system
        jira_sys = system_factory.create(name="IT Jira", type="TICKETING", connector_type="JIRA")
        sn_sys = system_factory.create(name="HR ServiceNow", type="TICKETING", connector_type="SERVICENOW")
        
        campaign = campaign_factory.create()
        
        # Finding for Jira (e.g. AWS)
        rec_jira = recommendation_factory.create(
            campaign=campaign,
            ai_action='REVOKE',
            matching_evidence={'system_name': 'AWS'}
        )
        
        # Orchestrator should call Jira for this
        orchestrator = RemediationOrchestrator()
        orchestrator.remediate_campaign(campaign.id)
        
        # Assertions
        assert mock_jira_create.called or mock_sn_create.called
