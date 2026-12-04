import json
import hmac
import hashlib
import time
from datetime import timedelta
from unittest.mock import patch, MagicMock

from django.test import TestCase, Client, override_settings
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.systems.models import System, SystemSyncRequest, SystemUser
from apps.systems.services.sync_service import SystemSyncService
from apps.systems.management.commands.send_sync_reminders import Command as ReminderCommand

User = get_user_model()

@override_settings(SLACK_SIGNING_SECRET='test_secret', SLACK_BOT_TOKEN='test_token')
class TestSlackSyncFlow(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(email='test@example.com', password='StrongTestPass!2026#X', name='Test User')
        self.system = System.objects.create(
            name='Test System',
            type=System.SystemType.SAAS,
            status=System.SystemStatus.ACTIVE,
            system_owner_slack_id='C12345678', # Channel ID
            connection_method=System.ConnectionMethod.MANUAL_UPLOAD
        )
        self.signing_secret = 'test_secret'
        self.webhook_url = '/api/webhooks/slack/'

    @patch('apps.systems.services.sync_service.SlackService')
    def test_end_to_end_slack_sync_flow(self, MockSlackService):
        """
        Tests the complete flow: Initiate -> Upload -> Process -> Verify
        """
        # --- 1. Initiate Request ---
        
        # Setup mocks
        mock_slack_service = MockSlackService.return_value
        mock_slack_service.send_message.return_value = {'ts': '1234567890.123456'}
        
        service = SystemSyncService()
        sync_request = service.initiate_request(self.system.id, self.user.id)
        
        # Verify request created
        self.assertEqual(sync_request.status, SystemSyncRequest.Status.PENDING)
        self.assertEqual(sync_request.thread_ts, '1234567890.123456')
        
        # Verify Slack message sent
        mock_slack_service.send_message.assert_called_once()
        call_args = mock_slack_service.send_message.call_args
        self.assertEqual(call_args.kwargs['channel'], 'C12345678')
        self.assertIn("access review has been initiated", call_args.kwargs['text'])

        # --- 2. Simulate User Upload (Image) ---
        
        # Create webhook payload
        # This simulates a user replying to the thread with an image
        payload = {
            "token": "verification_token",
            "team_id": "T12345678",
            "api_app_id": "A12345678",
            "event": {
                "type": "message",
                "files": [
                    {
                        "id": "F12345678",
                        "created": 1234567890,
                        "timestamp": 1234567890,
                        "name": "users.png",
                        "title": "users.png",
                        "mimetype": "image/png",
                        "filetype": "png",
                        "pretty_type": "PNG",
                        "user": "U12345678",
                        "editable": False,
                        "size": 12345,
                        "mode": "hosted",
                        "is_external": False,
                        "external_type": "",
                        "is_public": True,
                        "public_url_shared": False,
                        "display_as_bot": False,
                        "username": "",
                        "url_private": "https://files.slack.com/files-pri/T12345678-F12345678/users.png",
                        "url_private_download": "https://files.slack.com/files-pri/T12345678-F12345678/download/users.png",
                        "permalink": "https://test.slack.com/files/U12345678/F12345678/users.png",
                        "permalink_public": "https://slack-files.com/T12345678-F12345678-1234567890",
                    }
                ],
                "upload": True,
                "user": "U12345678",
                "display_as_bot": False,
                "ts": "1234567891.123456",
                "channel": "C12345678",
                "event_ts": "1234567891.123456",
                "thread_ts": sync_request.thread_ts # Important: reply to thread
            },
            "type": "event_callback",
            "event_id": "Ev12345678",
            "event_time": 1234567891,
            "authed_users": ["U12345678"]
        }
        
        # Generate signature
        timestamp = str(int(time.time()))
        body = json.dumps(payload)
        basestring = f"v0:{timestamp}:{body}".encode('utf-8')
        signature = 'v0=' + hmac.new(
            self.signing_secret.encode('utf-8'),
            basestring,
            hashlib.sha256
        ).hexdigest()
        
        # --- 3. Process Webhook & Verify Processing ---

        # Mock extraction service inside the view's call stack
        # Note: We patch the class where it is defined because it is imported locally in the function
        with patch('apps.systems.services.llm_vision_service.LLMVisionService') as MockVisionService:
            from apps.systems.models import ExtractionVerification

            mock_slack_service.download_file.return_value = b"fake_image_bytes"

            mock_vision_service = MockVisionService.return_value
            mock_vision_service.extract_users_from_images.return_value = {
                'users': [
                    {'name': 'John Doe', 'email': 'john.doe@example.com', 'status': 'active'},
                    {'name': 'Jane Smith', 'email': 'jane.smith@example.com', 'status': 'inactive'},
                ],
                'metadata': {'is_stale': False},
            }

            response = self.client.post(
                self.webhook_url,
                data=body,
                content_type='application/json',
                HTTP_X_SLACK_REQUEST_TIMESTAMP=timestamp,
                HTTP_X_SLACK_SIGNATURE=signature,
            )

            self.assertEqual(response.status_code, 200)

            verification = ExtractionVerification.objects.get(sync_request=sync_request)
            self.assertEqual(verification.status, ExtractionVerification.Status.PENDING)
            service.confirm_verification(verification.id, self.user)

            sync_request.refresh_from_db()
            self.assertEqual(sync_request.status, SystemSyncRequest.Status.COMPLETED)

            self.assertEqual(SystemUser.objects.filter(system=self.system).count(), 2)
            john = SystemUser.objects.get(email='john.doe@example.com')
            self.assertEqual(john.name, 'John Doe')

            self.assertTrue(mock_slack_service.send_message.call_count >= 2)
            last_call_args = mock_slack_service.send_message.call_args
            self.assertIn("Successfully extracted", last_call_args.kwargs['text'])
            self.assertEqual(last_call_args.kwargs['thread_ts'], sync_request.thread_ts)

    @patch('apps.systems.services.sync_service.SlackService')
    def test_reminder_logic(self, MockSlackService):
        """
        Tests that reminders are sent for old pending requests.
        """
        # Create an old pending request
        mock_slack_service = MockSlackService.return_value
        mock_slack_service.send_message.return_value = {'ts': 'reminder_ts'}
        
        old_time = timezone.now() - timedelta(hours=25)
        
        sync_request = SystemSyncRequest.objects.create(
            system=self.system,
            requester=self.user,
            status=SystemSyncRequest.Status.PENDING,
            channel_id='C12345678',
            thread_ts='1234567890.123456'
        )
        # Update created_at manually to simulate old request
        SystemSyncRequest.objects.filter(id=sync_request.id).update(created_at=old_time)
        
        # Run management command
        command = ReminderCommand()
        command.handle()
        
        # Verify reminder sent
        sync_request.refresh_from_db()
        self.assertEqual(sync_request.retry_count, 1)
        self.assertIsNotNone(sync_request.last_reminded_at)
        
        mock_slack_service.send_message.assert_called()
        call_args = mock_slack_service.send_message.call_args
        self.assertIn("Reminder", call_args.kwargs['text'])
        self.assertEqual(call_args.kwargs['thread_ts'], sync_request.thread_ts)

    @patch('apps.systems.services.sync_service.SlackService')
    def test_webhook_invalid_signature(self, MockSlackService):
        """
        Tests that invalid signatures are rejected.
        """
        payload = {"foo": "bar"}
        timestamp = str(int(time.time()))
        signature = "v0=invalid_signature"
        
        response = self.client.post(
            self.webhook_url,
            data=payload,
            content_type='application/json',
            HTTP_X_SLACK_REQUEST_TIMESTAMP=timestamp,
            HTTP_X_SLACK_SIGNATURE=signature
        )
        
        self.assertEqual(response.status_code, 403)
