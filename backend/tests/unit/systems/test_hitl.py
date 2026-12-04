import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from apps.systems.models import ExtractionVerification, SystemSyncRequest, SystemUser

@pytest.mark.django_db
class TestHITLVerification:
    """
    Tests for Phase 2.2: Human-in-the-Loop Verification UI.
    """

    def test_slack_submission_stages_for_verification(self, mock_slack, system_factory, user_factory):
        """
        Verify that a Slack submission creates a pending verification instead of committing users.
        """
        from apps.systems.services.sync_service import SystemSyncService
        
        system = system_factory.create(name="Test System")
        user = user_factory.create()
        sync_req = SystemSyncRequest.objects.create(system=system, requester=user, thread_ts="123")
        
        service = SystemSyncService()
        files = [{'url_private_download': 'http://fake.url', 'filetype': 'csv'}]
        
        # Mock download_file to return dummy CSV
        with pytest.MonkeyPatch().context() as mp:
            mp.setattr(service.slack_service, 'download_file', lambda url: b"name,email\nJohn Doe,john@test.com")
            service.process_slack_submission(files, "here is the list", "123")
        
        # Verify verification record created
        verification = ExtractionVerification.objects.get(sync_request=sync_req)
        assert verification.status == ExtractionVerification.Status.PENDING
        assert len(verification.extracted_data) == 1
        
        # Verify NO system users created yet
        assert SystemUser.objects.filter(system=system).count() == 0

    def test_approve_verification_commits_data(self, system_factory, user_factory):
        """
        Verify that approving a verification via API commits the data.
        """
        api_client = APIClient()
        admin = user_factory.create(role='GLOBAL_ADMIN')
        api_client.force_authenticate(user=admin)
        
        system = system_factory.create()
        sync_req = SystemSyncRequest.objects.create(system=system, requester=admin)
        verification = ExtractionVerification.objects.create(
            sync_request=sync_req,
            extracted_data=[{'name': 'Bob', 'email': 'bob@test.com'}]
        )
        
        url = reverse('verification-approve', args=[verification.id])
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        
        # Verify data committed
        assert SystemUser.objects.filter(system=system, email='bob@test.com').exists()
        
        # Verify status updated
        verification.refresh_from_db()
        assert verification.status == ExtractionVerification.Status.APPROVED
        assert verification.verified_by == admin
