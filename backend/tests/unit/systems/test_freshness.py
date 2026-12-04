import pytest
from unittest.mock import MagicMock, patch
from apps.systems.services.sync_service import SystemSyncService
from apps.systems.models import ExtractionVerification, SystemSyncRequest

@pytest.mark.django_db
class TestEvidenceFreshness:
    """
    Tests for Phase 4.3: Evidence Freshness Fraud Prevention.
    """

    def test_stale_evidence_triggers_slack_warning(self, system_factory, user_factory, mocker):
        # 1. Setup
        mock_web_client = mocker.patch('apps.systems.services.slack_service.WebClient')
        mock_slack_instance = mock_web_client.return_value
        
        # Mock success for chat_postMessage
        mock_slack_instance.chat_postMessage.return_value = MagicMock(data={'ok': True})
        
        # Mock AI detecting stale evidence
        with patch('apps.systems.services.llm_vision_service.LLMVisionService.extract_users_from_images') as mock_extract:
            mock_extract.return_value = {
                'users': [{'name': 'Old User', 'email': 'old@test.com'}],
                'metadata': {
                    'is_stale': True,
                    'detected_system_date': '2023-01-01',
                    'freshness_rationale': 'Screenshot shows clock from 2023.'
                }
            }
            
            system = system_factory.create(name="Stale System")
            user = user_factory.create()
            sync_req = SystemSyncRequest.objects.create(
                system=system, 
                requester=user, 
                thread_ts="stale-thread",
                channel_id="C12345"
            )
            
            service = SystemSyncService()
            files = [{'url_private_download': 'http://fake.url', 'filetype': 'png'}]
            
            # 2. Act
            with pytest.MonkeyPatch().context() as mp:
                mp.setattr(service.slack_service, 'download_file', lambda url: b"fake-image")
                service.process_slack_submission(files, "here is the proof", "stale-thread")
        
        # 3. Assertions
        verification = ExtractionVerification.objects.get(sync_request=sync_req)
        assert verification.metadata['is_stale'] is True
        
        # Verify Slack message contained the warning
        calls = mock_slack_instance.chat_postMessage.call_args_list
        last_message = calls[-1].kwargs['text']
        assert "WARNING" in last_message
        assert "Stale Evidence" in last_message
