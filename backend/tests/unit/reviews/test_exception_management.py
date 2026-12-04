import pytest
from django.utils import timezone
from datetime import timedelta
from apps.reviews.services.review_service import ReviewService
from apps.reviews.models import Recommendation, PendingDeprovisioning

@pytest.mark.django_db
class TestExceptionManagement:
    """
    Tests for Phase 13.2: Exception Management (JIT / Temporary Access).
    """

    def test_manager_can_approve_with_expiry(self, recommendation_factory, user_factory):
        reviewer = user_factory.create(role='COMPANY_ADMIN')
        rec = recommendation_factory.create(reviewer=reviewer, ai_action='REVOKE', status='PENDING')
        
        service = ReviewService()
        expiry_date = timezone.now() + timedelta(days=2)
        
        # Act
        service.approve_recommendation(rec.id, reviewer, expires_at=expiry_date)
        
        # Assert
        rec.refresh_from_db()
        assert rec.status == 'APPROVED_MANUAL'
        assert rec.expires_at is not None
        assert rec.expires_at == expiry_date

    def test_sweep_expired_approvals_queues_deprovisioning(self, recommendation_factory):
        # 1. Setup: Create an expired recommendation
        past_date = timezone.now() - timedelta(days=1)
        rec_expired = recommendation_factory.create(
            status='APPROVED_MANUAL',
            expires_at=past_date,
            ai_action='REVOKE' # Even if it was approved, we queue it for revoke now
        )
        
        # Create a valid recommendation
        future_date = timezone.now() + timedelta(days=1)
        rec_valid = recommendation_factory.create(
            status='APPROVED_MANUAL',
            expires_at=future_date,
            ai_action='REVOKE'
        )

        # 2. Act
        service = ReviewService()
        stats = service.sweep_expired_approvals()

        # 3. Assert
        assert stats['expired_count'] == 1
        
        rec_expired.refresh_from_db()
        assert rec_expired.status == 'PENDING_DEPROVISIONING'
        assert PendingDeprovisioning.objects.filter(recommendation=rec_expired).exists()
        
        rec_valid.refresh_from_db()
        assert rec_valid.status == 'APPROVED_MANUAL'
