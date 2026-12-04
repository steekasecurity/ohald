import pytest
from apps.reviews.services.reviewers.rules.rules import GlobalPolicyRule
from apps.reviews.models import GlobalPolicy
from apps.reviews.services.reviewers.deterministic import DeterministicReviewer

@pytest.mark.django_db
class TestHardPolicyEngine:
    """
    Tests for Phase 13.1: Hard Policy Engine (Guardrails).
    """

    def test_global_deny_policy_flags_revoke(self, system_factory, user_factory):
        # 1. Setup Policy: Marketing cannot be Admin in AWS
        aws_system = system_factory.create(name="AWS")
        GlobalPolicy.objects.create(
            name="No Marketing AWS Admins",
            rule_type='DENY',
            target_system=aws_system,
            restricted_department="Marketing",
            restricted_role="Admin"
        )
        
        # 2. Setup User Data
        user_data = {
            'email': 'marketer@test.com',
            'user_type': 'HUMAN',
            'role': 'AdministratorAccess'
        }
        
        hris_user = {
            'email': 'marketer@test.com', 
            'status': 'active',
            'department': 'Marketing'
        }
        
        # 3. Act
        reviewer = DeterministicReviewer()
        results = reviewer.generate_recommendations("AWS", [user_data], [hris_user])
        
        # 4. Assert
        assert len(results) == 1
        assert results[0]['ai_action'] == 'REVOKE'
        assert 'POLICY VIOLATION' in results[0]['ai_citation']
