import pytest
from apps.reviews.services.reviewers.rules.rules import PeerGroupRule
from apps.reviews.services.reviewers.deterministic import DeterministicReviewer

@pytest.mark.django_db
class TestPeerGroupAnalysis:
    """
    Tests for Phase 13.4: Peer Group Analysis (Outlier Detection).
    """

    def test_unique_access_triggers_outlier_warning(self):
        # 1. Setup Data
        hris_users = [
            {'email': 'eng1@test.com', 'department': 'Engineering', 'status': 'active'},
            {'email': 'eng2@test.com', 'department': 'Engineering', 'status': 'active'},
            {'email': 'eng3@test.com', 'department': 'Engineering', 'status': 'active'},
            {'email': 'sales1@test.com', 'department': 'Sales', 'status': 'active'}
        ]
        
        target_users = [
            # Standard access (multiple peers have it)
            {'email': 'eng1@test.com', 'role': 'Developer'},
            {'email': 'eng2@test.com', 'role': 'Developer'},
            
            # Anomaly access (no other Engineering peer has this)
            {'email': 'eng3@test.com', 'role': 'ProductionDBAdmin'},
            
            # Sales user with unique access (but no peers to compare against, so should not flag)
            {'email': 'sales1@test.com', 'role': 'SalesforceAdmin'}
        ]

        # 2. Act
        reviewer = DeterministicReviewer()
        results = reviewer.generate_recommendations("AWS", target_users, hris_users)

        # 3. Assertions
        # Eng1: Approved (Active)
        # Eng2: Approved (Active)
        # Eng3: Downgrade (Peer Anomaly)
        # Sales1: Approved (Active - no peers to violate)
        
        eng3_result = next((r for r in results if r['email'] == 'eng3@test.com'), None)
        assert eng3_result is not None
        assert eng3_result['ai_action'] == 'DOWNGRADE'
        assert 'peer group' in eng3_result['ai_citation'].lower()
        assert '0%' in eng3_result['ai_citation']

        eng1_result = next((r for r in results if r['email'] == 'eng1@test.com'), None)
        assert eng1_result['ai_action'] == 'APPROVE'

        sales1_result = next((r for r in results if r['email'] == 'sales1@test.com'), None)
        assert sales1_result['ai_action'] == 'APPROVE'
