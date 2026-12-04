import pytest
import uuid
from unittest.mock import patch
from apps.reviews.services.deprovisioning.service import DeprovisioningService
from apps.reviews.models import PendingDeprovisioning

@pytest.mark.django_db
class TestGAReadinessSafety:
    """
    Tests for Phase 18.1 & 18.2: Reconciliation & Guardrails.
    """

    def test_safety_throttle_locks_on_bulk_revocation(self, user_factory, recommendation_factory):
        # 1. Setup: 10 active users in Org (Valid UUID)
        org_id = uuid.uuid4()
        for _ in range(10):
            user_factory.create(organization_id=org_id, is_active=True)
        
        # Set context manually for the service
        from apps.core.context import set_current_organization_id, clear_current_organization_id
        set_current_organization_id(org_id)
        
        try:
            # 2. Act: Queue 2 revocations (20% of users, > 10% threshold)
            service = DeprovisioningService()
            
            rec1 = recommendation_factory.create(ai_action='REVOKE', organization_id=org_id)
            service.queue_deprovisioning(rec1.id)
            
            rec2 = recommendation_factory.create(ai_action='REVOKE', organization_id=org_id)
            service.queue_deprovisioning(rec2.id)

            # 3. Assertions
            # We use all_objects to bypass the context filter if needed, 
            # but since we set the context, standard manager should work.
            pending2 = PendingDeprovisioning.objects.get(recommendation=rec2)
            assert pending2.status == 'LOCKED_BY_GUARDRAIL'
        finally:
            clear_current_organization_id()

    @pytest.mark.parametrize("still_has_access,expected_status", [(True, 'REMEDIATION_FAILED'), (False, 'EXECUTED')])
    @patch('apps.systems.services.sync_service.SyncService.sync_system')
    def test_reconciliation_loop_detects_failure(self, mock_sync, still_has_access, expected_status, system_factory, recommendation_factory, system_user_factory):
        # 1. Setup
        org_id = uuid.uuid4()
        from apps.core.context import set_current_organization_id, clear_current_organization_id
        set_current_organization_id(org_id)
        
        try:
            system = system_factory.create(name="AWS", organization_id=org_id)
            rec = recommendation_factory.create(ai_action='REVOKE', matching_evidence={'system_name': 'AWS'}, organization_id=org_id)
            pending = PendingDeprovisioning.objects.create(recommendation=rec, status='EXECUTED', organization_id=org_id)
            
            if still_has_access:
                # User still exists in registry after "successful" technical call
                system_user_factory.create(system=system, email=rec.user.email, organization_id=org_id)

            # 2. Act
            service = DeprovisioningService()
            service.reconcile_revocation(pending.id)

            # 3. Assertions
            pending.refresh_from_db()
            assert pending.status == expected_status
        finally:
            clear_current_organization_id()
