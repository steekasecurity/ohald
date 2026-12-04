import pytest
from django.utils import timezone
from apps.systems.models import System, SystemSyncRequest
from apps.users.models import User

@pytest.mark.django_db
class TestSystemSyncRequestModel:

    @pytest.fixture
    def user(self):
        return User.objects.create(
            email="test@example.com",
            name="Test User",
            role=User.Role.GLOBAL_ADMIN
        )

    @pytest.fixture
    def system(self):
        return System.objects.create(
            name="Test System",
            type=System.SystemType.SAAS,
            status=System.SystemStatus.ACTIVE,
            system_owner_slack_id="C12345678"
        )

    def test_create_sync_request(self, user, system):
        request = SystemSyncRequest.objects.create(
            system=system,
            requester=user,
            status=SystemSyncRequest.Status.PENDING,
            channel_id="C12345678"
        )
        assert request.pk is not None
        assert request.status == SystemSyncRequest.Status.PENDING
        assert request.system == system
        assert request.requester == user
        assert request.channel_id == "C12345678"
        assert request.retry_count == 0
        assert request.created_at is not None

    def test_status_transition(self, user, system):
        request = SystemSyncRequest.objects.create(
            system=system,
            requester=user,
            status=SystemSyncRequest.Status.PENDING
        )
        
        request.status = SystemSyncRequest.Status.COMPLETED
        request.save()
        
        request.refresh_from_db()
        assert request.status == SystemSyncRequest.Status.COMPLETED

    def test_history_tracking(self, user, system):
        request = SystemSyncRequest.objects.create(
            system=system,
            requester=user,
            status=SystemSyncRequest.Status.PENDING
        )
        
        request.status = SystemSyncRequest.Status.COMPLETED
        request.save()
        
        assert request.history.count() == 2
        assert request.history.first().status == SystemSyncRequest.Status.COMPLETED
        assert request.history.last().status == SystemSyncRequest.Status.PENDING

    def test_default_values(self, user, system):
        request = SystemSyncRequest.objects.create(
            system=system,
            requester=user
        )
        assert request.status == SystemSyncRequest.Status.PENDING
        assert request.retry_count == 0
