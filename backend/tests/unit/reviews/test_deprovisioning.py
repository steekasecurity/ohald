import pytest
from unittest.mock import MagicMock, patch
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from apps.reviews.services.deprovisioning.service import DeprovisioningService
from apps.reviews.models import Recommendation, PendingDeprovisioning

@pytest.mark.django_db
class TestDeprovisioningEngine:
    """
    Tests for Phase 12.1 & 12.2: Polymorphic Deprovisioning Engine & Strong Gate.
    """

    def test_queue_deprovisioning_creates_pending_record(self, recommendation_factory):
        rec = recommendation_factory.create(ai_action='REVOKE', status='PENDING')
        
        service = DeprovisioningService()
        service.queue_deprovisioning(rec.id)
        
        rec.refresh_from_db()
        assert rec.status == 'PENDING_DEPROVISIONING'
        assert PendingDeprovisioning.objects.filter(recommendation=rec).exists()

    @patch('apps.reviews.services.deprovisioning.providers.aws.AWSDeprovisioningProvider.revoke_access')
    def test_strong_gate_enforcement(self, mock_revoke, system_factory, recommendation_factory, user_factory):
        # 1. Setup
        api_client = APIClient()
        admin = user_factory.create(role='GLOBAL_ADMIN')
        api_client.force_authenticate(user=admin)
        
        aws_sys = system_factory.create(name="AWS", connector_type="AWS", config={'region': 'us-east-1'})
        rec = recommendation_factory.create(
            ai_action='REVOKE', 
            status='PENDING_DEPROVISIONING',
            matching_evidence={'system_name': 'AWS'}
        )
        rec.user_id_external = 'bob-iam'
        rec.save()
        
        pending = PendingDeprovisioning.objects.create(recommendation=rec)
        
        # 2. Act: Try to execute without approval
        service = DeprovisioningService()
        with pytest.raises(PermissionError):
            service.execute_revocation(pending.id)
        
        # 3. Approve via API
        url_approve = reverse('deprovisioning-approve', args=[pending.id])
        response = api_client.post(url_approve)
        assert response.status_code == status.HTTP_200_OK
        
        # 4. Execute via API
        mock_revoke.return_value = {'status': 'success'}
        url_execute = reverse('deprovisioning-execute', args=[pending.id])
        response = api_client.post(url_execute)
        
        assert response.status_code == status.HTTP_200_OK
        
        # 5. Assertions
        pending.refresh_from_db()
        assert pending.status == 'EXECUTED'
        assert mock_revoke.called

    @patch('apps.reviews.services.deprovisioning.providers.aws.AWSDeprovisioningProvider.revoke_access')
    @patch('apps.reviews.services.remediation.orchestrator.RemediationOrchestrator.escalate_failure')
    def test_deprovisioning_failure_triggers_escalation(self, mock_escalate, mock_revoke, system_factory, recommendation_factory):
        # 1. Setup
        system_factory.create(name="AWS", type="SAAS", connector_type="AWS")
        rec = recommendation_factory.create(
            ai_action='REVOKE', 
            status='PENDING_DEPROVISIONING',
            matching_evidence={'system_name': 'AWS'}
        )
        pending = PendingDeprovisioning.objects.create(recommendation=rec, status='APPROVED')
        
        # 2. Act: Execute and fail
        mock_revoke.return_value = {'status': 'failed', 'error': 'API Timeout'}
        
        service = DeprovisioningService()
        success = service.execute_revocation(pending.id)
        
        # 3. Assertions
        assert success is False
        pending.refresh_from_db()
        assert pending.status == 'FAILED'
        # Verify escalation was called
        assert mock_escalate.called
        args, _ = mock_escalate.call_args
        assert args[0] == rec
        assert args[1] == 'API Timeout'
