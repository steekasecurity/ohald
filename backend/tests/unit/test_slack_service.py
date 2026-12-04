import pytest
from unittest.mock import patch, MagicMock
from django.test import override_settings
from apps.systems.services.slack_service import SlackService
from slack_sdk.errors import SlackApiError

class TestSlackService:

    @patch('apps.systems.services.slack_service.settings')
    @patch('apps.systems.services.slack_service.WebClient')
    def test_send_message(self, mock_web_client, mock_settings):
        mock_settings.SLACK_BOT_TOKEN = 'xoxb-test-token'
        mock_client_instance = MagicMock()
        mock_web_client.return_value = mock_client_instance
        mock_client_instance.chat_postMessage.return_value = MagicMock(data={'ts': '12345.67890'})

        service = SlackService()
        response = service.send_message(channel='C12345', text='Hello')

        mock_client_instance.chat_postMessage.assert_called_with(
            channel='C12345',
            text='Hello',
            thread_ts=None,
            blocks=None
        )
        assert response['ts'] == '12345.67890'

    @patch('apps.systems.services.slack_service.settings')
    @patch('apps.systems.services.slack_service.WebClient')
    def test_upload_file(self, mock_web_client, mock_settings):
        mock_settings.SLACK_BOT_TOKEN = 'xoxb-test-token'
        mock_client_instance = MagicMock()
        mock_web_client.return_value = mock_client_instance
        mock_client_instance.files_upload_v2.return_value = MagicMock(data={'file': {'id': 'F12345'}})

        service = SlackService()
        response = service.upload_file(channels=['C12345'], file='test.csv', title='Test File')

        # channels should be passed as a list if provided as a list
        mock_client_instance.files_upload_v2.assert_called_with(
            channels=['C12345'],
            file='test.csv',
            title='Test File',
            thread_ts=None
        )
        assert response['file']['id'] == 'F12345'

    @patch('apps.systems.services.slack_service.settings')
    @patch('apps.systems.services.slack_service.WebClient')
    def test_upload_file_single(self, mock_web_client, mock_settings):
        mock_settings.SLACK_BOT_TOKEN = 'xoxb-test-token'
        mock_client_instance = MagicMock()
        mock_web_client.return_value = mock_client_instance
        mock_client_instance.files_upload_v2.return_value = MagicMock(data={'file': {'id': 'F12345'}})

        service = SlackService()
        response = service.upload_file(channels='C12345', file='test.csv', title='Test File')

        # single channel should be passed as 'channel'
        mock_client_instance.files_upload_v2.assert_called_with(
            channel='C12345',
            file='test.csv',
            title='Test File',
            thread_ts=None
        )
        assert response['file']['id'] == 'F12345'

    @patch('apps.systems.services.slack_service.settings')
    @patch('apps.systems.services.slack_service.WebClient')
    def test_send_message_error(self, mock_web_client, mock_settings):
        mock_settings.SLACK_BOT_TOKEN = 'xoxb-test-token'
        mock_client_instance = MagicMock()
        mock_web_client.return_value = mock_client_instance
        
        # Mock SlackApiError
        error_response = {'error': 'channel_not_found'}
        mock_client_instance.chat_postMessage.side_effect = SlackApiError(message="Error", response=error_response)

        service = SlackService()
        with pytest.raises(SlackApiError):
            service.send_message(channel='C12345', text='Hello')
