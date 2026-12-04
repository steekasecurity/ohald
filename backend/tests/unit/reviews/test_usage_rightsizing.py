import pytest
from apps.reviews.services.reviewers.deterministic import DeterministicReviewer

class TestLeastPrivilegeUsage:
    """
    Tests for Phase 4.2: Usage-Based Rightsizing.
    """

    def test_high_privilege_no_usage_flags_downgrade(self):
        """
        Verify that a user with 'Owner' role but 0 write actions is recommended for DOWNGRADE.
        """
        user_data = {
            'email': 'admin@test.com',
            'user_id': 'admin-123',
            'user_type': 'HUMAN',
            'role': 'Owner',
            'raw_data': {
                'usage_metrics': {
                    'write_actions_count': 0,
                    'last_write_at': None,
                    'read_actions_count': 450
                }
            }
        }
        
        # User IS active in HRIS
        hris_user = {'email': 'admin@test.com', 'status': 'active'}
        
        reviewer = DeterministicReviewer()
        results = reviewer.generate_recommendations("AWS", [user_data], [hris_user])
        
        assert len(results) == 1
        assert results[0]['ai_action'] == 'DOWNGRADE'
        assert 'least privilege' in results[0]['ai_citation'].lower()
        assert 'write actions' in results[0]['ai_citation'].lower()

    def test_high_privilege_with_usage_flags_approve(self):
        """
        Verify that a user with 'Owner' role who IS using it stays as APPROVE.
        """
        user_data = {
            'email': 'active-admin@test.com',
            'user_id': 'admin-456',
            'user_type': 'HUMAN',
            'role': 'Owner',
            'raw_data': {
                'usage_metrics': {
                    'write_actions_count': 12,
                    'last_write_at': '2026-05-20T10:00:00Z'
                }
            }
        }
        
        hris_user = {'email': 'active-admin@test.com', 'status': 'active'}
        
        reviewer = DeterministicReviewer()
        results = reviewer.generate_recommendations("AWS", [user_data], [hris_user])
        
        assert len(results) == 1
        assert results[0]['ai_action'] == 'APPROVE'
