import pytest
from django.utils import timezone
from datetime import timedelta
from apps.reviews.services.reviewers.deterministic import DeterministicReviewer

@pytest.fixture
def reviewer():
    return DeterministicReviewer()

def test_orphan_account_human(reviewer):
    target_users = [{'email': 'orphan@example.com', 'user_type': 'HUMAN'}]
    hris_users = []
    
    recs = reviewer.generate_recommendations("Test System", target_users, hris_users)
    
    assert len(recs) == 1
    assert recs[0]['ai_action'] == 'REVOKE'
    assert 'not found in HRIS' in recs[0]['ai_citation']
    assert recs[0]['matching_evidence']['reason'] == 'orphan_account'

def test_orphan_account_service(reviewer):
    target_users = [{'email': 'service@example.com', 'user_type': 'SERVICE_ACCOUNT'}]
    hris_users = []
    
    recs = reviewer.generate_recommendations("Test System", target_users, hris_users)
    
    assert len(recs) == 1
    assert recs[0]['ai_action'] == 'DOWNGRADE'
    assert 'Service account' in recs[0]['ai_citation']
    assert recs[0]['matching_evidence']['reason'] == 'orphan_account'

def test_terminated_user(reviewer):
    target_users = [{'email': 'terminated@example.com'}]
    hris_users = [{'email': 'terminated@example.com', 'status': 'terminated'}]
    
    recs = reviewer.generate_recommendations("Test System", target_users, hris_users)
    
    assert len(recs) == 1
    assert recs[0]['ai_action'] == 'REVOKE'
    assert 'terminated' in recs[0]['ai_citation']
    assert recs[0]['matching_evidence']['reason'] == 'terminated_user'

def test_stale_identity(reviewer):
    last_login = timezone.now() - timedelta(days=91)
    target_users = [{'email': 'stale@example.com', 'last_login': last_login}]
    hris_users = [{'email': 'stale@example.com', 'status': 'active'}]
    
    recs = reviewer.generate_recommendations("Test System", target_users, hris_users)
    
    assert len(recs) == 1
    assert recs[0]['ai_action'] == 'REVOKE'
    assert 'inactive for 91 days' in recs[0]['ai_citation']
    assert recs[0]['matching_evidence']['reason'] == 'stale_account'

def test_high_privilege_service_account(reviewer):
    target_users = [{'email': 'admin-svc@example.com', 'user_type': 'SERVICE_ACCOUNT', 'role': 'Administrator'}]
    hris_users = [{'email': 'admin-svc@example.com', 'status': 'active'}]
    
    recs = reviewer.generate_recommendations("Test System", target_users, hris_users)
    
    assert len(recs) == 1
    assert recs[0]['ai_action'] == 'DOWNGRADE'
    assert 'administrative privileges' in recs[0]['ai_citation']
    assert recs[0]['matching_evidence']['reason'] == 'high_privilege_service_account'

def test_active_user(reviewer):
    target_users = [{'email': 'active@example.com'}]
    hris_users = [{'email': 'active@example.com', 'status': 'active'}]
    
    recs = reviewer.generate_recommendations("Test System", target_users, hris_users)
    
    assert len(recs) == 1
    assert recs[0]['ai_action'] == 'APPROVE'
    assert 'active in HRIS' in recs[0]['ai_citation']
    assert recs[0]['matching_evidence']['reason'] == 'active_user'
