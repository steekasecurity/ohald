import pytest
from datetime import timedelta
from django.utils import timezone
from apps.reviews.services.reviewers.deterministic import DeterministicReviewer

class TestServiceAccountGovernance:
    """
    Tests for Phase 4.1: Service Account Discovery.
    """

    def test_stale_high_privilege_service_account_flags_revoke(self):
        """
        Verify that a service account with Admin access that hasn't logged in for 100 days is flagged for REVOKE.
        """
        stale_date = timezone.now() - timedelta(days=100)
        
        user_data = {
            'email': 'backup-admin@aws.com',
            'user_id': 'arn:aws:iam::123:user/backup-admin',
            'user_type': 'SERVICE_ACCOUNT',
            'role': 'AdministratorAccess',
            'last_login': stale_date
        }
        
        # Service accounts are NOT in HRIS
        reviewer = DeterministicReviewer()
        results = reviewer.generate_recommendations("AWS", [user_data], [])
        
        assert len(results) == 1
        # It should NOT be auto-approved anymore
        assert results[0]['ai_action'] == 'REVOKE'
        assert 'stale' in results[0]['ai_citation'].lower()

    def test_orphan_service_account_no_longer_auto_approved(self):
        """
        Verify that service accounts not in HRIS are no longer auto-approved as 'Normal behavior'.
        """
        user_data = {
            'email': 'mystery-bot@gcp.com',
            'user_id': 'bot-456',
            'user_type': 'SERVICE_ACCOUNT',
            'role': 'Viewer'
        }
        
        reviewer = DeterministicReviewer()
        results = reviewer.generate_recommendations("GCP", [user_data], [])
        
        assert len(results) == 1
        # Should be flagged for review/downgrade instead of blindly approved
        assert results[0]['ai_action'] in ['REVOKE', 'DOWNGRADE']
