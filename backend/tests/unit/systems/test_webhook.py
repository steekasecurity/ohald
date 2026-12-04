import pytest
from unittest.mock import patch, MagicMock
from rest_framework.test import APIClient
from rest_framework import status
from django.urls import reverse
from apps.systems.models import System, SystemSyncRequest, SystemUser
from django.utils import timezone
import hmac
import hashlib
import json
from django.contrib.auth import get_user_model
from django.test import override_settings

User = get_user_model()

@pytest.mark.django_db
class TestSlackWebhook:
    def setup_method(self):
        self.client = APIClient()
        self.url = reverse('slack_webhook') 
        print(f"URL: {self.url}")
        
        self.user_obj = User.objects.create(name="Test User", email="test@example.com")
        
        self.system = System.objects.create(
            name="Test System",
            type="SAAS",
            status="ACTIVE",
            system_owner_slack_id="C12345"
        )
        self.system_user = SystemUser.objects.create(
            system=self.system,
            user_id="existing@example.com",
            name="Existing User",
            email="existing@example.com"
        )
        self.sync_request = SystemSyncRequest.objects.create(
            system=self.system,
            requester=self.user_obj,
            status="PENDING",
            thread_ts="1234567890.123456",
            channel_id="C12345"
        )

    def _sign_request(self, body_content, secret="test_secret"):
        timestamp = str(int(timezone.now().timestamp()))
        basestring = f"v0:{timestamp}:{body_content}".encode('utf-8')
        signature = 'v0=' + hmac.new(
            secret.encode('utf-8'),
            basestring,
            hashlib.sha256
        ).hexdigest()
        return signature, timestamp

    @patch('apps.systems.views.webhook_views.settings')
    def test_url_verification(self, mock_settings):
        mock_settings.SLACK_SIGNING_SECRET = "test_secret"
        data = {
            "type": "url_verification",
            "challenge": "test_challenge"
        }
        # For verification to pass, we need exact body match. 
        # APIClient converts data to JSON string for us.
        json_data = json.dumps(data)
        signature, timestamp = self._sign_request(json_data)
        
        response = self.client.post(
            self.url,
            data=json_data,
            content_type='application/json',
            HTTP_X_SLACK_SIGNATURE=signature,
            HTTP_X_SLACK_REQUEST_TIMESTAMP=timestamp
        )
        
        if response.status_code != 200:
             print(f"Response Content: {response.content}")

        assert response.status_code == status.HTTP_200_OK
        assert response.data['challenge'] == "test_challenge"

    @override_settings(SLACK_BOT_TOKEN="test_token")
    @patch('apps.systems.views.webhook_views.settings')
    @patch('apps.systems.services.sync_service.SystemSyncService.process_slack_submission')
    def test_event_callback_file_share(self, mock_process, mock_settings):
        mock_settings.SLACK_SIGNING_SECRET = "test_secret"
        event_data = {
            "type": "event_callback",
            "event": {
                "type": "message",
                "thread_ts": self.sync_request.thread_ts,
                "text": "Here is the CSV",
                "files": [
                    {
                        "url_private_download": "https://slack.com/files/download",
                        "filetype": "csv"
                    }
                ]
            }
        }

        with patch('apps.systems.views.webhook_views.SlackWebhookView._verify_slack_request', return_value=True):
            response = self.client.post(
                self.url,
                data=event_data,
                format='json'
            )

        assert response.status_code == status.HTTP_200_OK
        mock_process.assert_called_once_with(
            [{"url_private_download": "https://slack.com/files/download", "filetype": "csv"}],
            "Here is the CSV",
            self.sync_request.thread_ts
        )

    @override_settings(SLACK_BOT_TOKEN="test_token")
    @patch('apps.systems.services.slack_service.SlackService.download_file')
    @patch('apps.systems.services.slack_service.SlackService.send_message')
    def test_process_slack_file_csv(self, mock_send, mock_download):
        from apps.systems.services.sync_service import SystemSyncService
        from apps.systems.models import ExtractionVerification

        csv_content = b"""name,email,role
New User,new@example.com,User
"""
        mock_download.return_value = csv_content

        service = SystemSyncService()
        service.process_slack_submission(
            [{"url_private_download": "http://url", "filetype": "csv"}],
            "",
            self.sync_request.thread_ts
        )

        verification = ExtractionVerification.objects.get(sync_request=self.sync_request)
        assert verification.status == ExtractionVerification.Status.PENDING
        service.confirm_verification(verification.id, self.user_obj)

        self.sync_request.refresh_from_db()
        assert self.sync_request.status == "COMPLETED"
        assert SystemUser.objects.filter(email="new@example.com").exists()
        mock_send.assert_called()

    @override_settings(SLACK_BOT_TOKEN="test_token")
    @patch('apps.systems.services.slack_service.SlackService.download_file')
    @patch('apps.systems.services.slack_service.SlackService.send_message')
    @patch('apps.systems.services.llm_vision_service.LLMVisionService.extract_users_from_images')
    def test_process_slack_file_image(self, mock_extract, mock_send, mock_download):
        from apps.systems.services.sync_service import SystemSyncService
        from apps.systems.models import ExtractionVerification

        mock_download.return_value = b"image_data"
        mock_extract.return_value = {
            "users": [{"name": "Image User", "email": "image@example.com", "role": "Admin"}],
            "metadata": {"is_stale": False},
        }

        service = SystemSyncService()
        service.process_slack_submission(
            [{"url_private_download": "http://url", "filetype": "jpg"}],
            "",
            self.sync_request.thread_ts
        )

        verification = ExtractionVerification.objects.get(sync_request=self.sync_request)
        service.confirm_verification(verification.id, self.user_obj)

        self.sync_request.refresh_from_db()
        assert self.sync_request.status == "COMPLETED"
        assert SystemUser.objects.filter(email="image@example.com").exists()
