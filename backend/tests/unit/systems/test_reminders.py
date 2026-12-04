import pytest
from unittest.mock import patch, MagicMock
from django.utils import timezone
from datetime import timedelta
from django.core.management import call_command
from apps.systems.models import SystemSyncRequest, System
from apps.users.models import User
from apps.systems.services.sync_service import SystemSyncService

@pytest.fixture
def system(db):
    return System.objects.create(name="Test System", system_owner_slack_id="C12345")

@pytest.fixture
def user(db):
    return User.objects.create_user(email="test@example.com", name="Test User", password="StrongTestPass!2026#X")

@pytest.fixture
def sync_request(db, system, user):
    return SystemSyncRequest.objects.create(
        system=system,
        requester=user,
        status=SystemSyncRequest.Status.PENDING,
        channel_id="C12345",
        thread_ts="1234567890.123456"
    )

@pytest.fixture(autouse=True)
def mock_settings(settings):
    settings.SLACK_BOT_TOKEN = 'test-token'

@pytest.mark.django_db
class TestSyncReminders:
    
    @patch('apps.systems.services.sync_service.SlackService')
    def test_send_reminder_eligible(self, MockSlackService, sync_request):
        # Setup
        mock_slack = MockSlackService.return_value
        # Mock send_message response
        mock_slack.send_message.return_value = {'ok': True, 'ts': '1234567890.123456'}
        
        service = SystemSyncService()
        
        # Execute
        service.send_reminder(sync_request.id)
        
        # Verify
        mock_slack.send_message.assert_called_once()
        args, kwargs = mock_slack.send_message.call_args
        assert kwargs['channel'] == sync_request.channel_id
        assert kwargs['thread_ts'] == sync_request.thread_ts
        assert "Reminder" in kwargs['text']
        
        sync_request.refresh_from_db()
        assert sync_request.retry_count == 1
        assert sync_request.last_reminded_at is not None

    @patch('apps.systems.services.sync_service.SlackService')
    def test_send_reminder_not_eligible_status(self, MockSlackService, sync_request):
        mock_slack = MockSlackService.return_value
        service = SystemSyncService()
        
        sync_request.status = SystemSyncRequest.Status.COMPLETED
        sync_request.save()
        
        service.send_reminder(sync_request.id)
        
        mock_slack.send_message.assert_not_called()
        
    @patch('apps.systems.services.sync_service.SlackService')
    def test_max_retries(self, MockSlackService, sync_request):
        mock_slack = MockSlackService.return_value
        service = SystemSyncService()
        
        sync_request.retry_count = 3
        sync_request.save()
        
        service.send_reminder(sync_request.id)
        
        mock_slack.send_message.assert_called_once()
        args, kwargs = mock_slack.send_message.call_args
        assert "failed" in kwargs['text'].lower()
        
        sync_request.refresh_from_db()
        assert sync_request.status == SystemSyncRequest.Status.FAILED

    @patch('apps.systems.services.sync_service.SystemSyncService.send_reminder')
    def test_management_command(self, mock_send_reminder, sync_request):
        # Make eligible
        past = timezone.now() - timedelta(hours=25)
        SystemSyncRequest.objects.filter(id=sync_request.id).update(created_at=past)
        
        call_command('send_sync_reminders')
        
        mock_send_reminder.assert_called_with(sync_request.id)

    @patch('apps.systems.services.sync_service.SystemSyncService.send_reminder')
    def test_management_command_cooldown(self, mock_send_reminder, sync_request):
        # Make recently reminded
        recent = timezone.now() - timedelta(hours=1)
        sync_request.last_reminded_at = recent
        sync_request.save()
        
        call_command('send_sync_reminders')
        
        mock_send_reminder.assert_not_called()
