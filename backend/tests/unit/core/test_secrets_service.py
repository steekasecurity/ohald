import pytest
from unittest.mock import patch, MagicMock
from apps.core.services.secrets_service import (
    SecretsManager, 
    EnvSecretsProvider, 
    KMSSecretsProvider, 
    GCPSecretsProvider,
    AzureSecretsProvider,
    AWSSecretsManagerProvider
)

class TestSecretsService:
    """
    Tests for the Secrets Management system (Phase 1.1 & Phase 7).
    """

    def test_env_secrets_provider_returns_key(self, monkeypatch):
        # Setup: Mock environment variable
        monkeypatch.setenv('FIELD_ENCRYPTION_KEY', 'test-env-key')
        
        provider = EnvSecretsProvider()
        assert provider.get_key('FIELD_ENCRYPTION_KEY') == 'test-env-key'

    @patch('apps.core.services.secrets_service.boto3')
    def test_kms_secrets_provider_calls_aws(self, mock_boto3):
        # Setup: Mock KMS client and response
        mock_kms = mock_boto3.client.return_value
        mock_kms.decrypt.return_value = {'Plaintext': b'decrypted-key'}
        
        provider = KMSSecretsProvider(region='us-east-1')
        key = provider.get_key('abc')
        
        assert key == 'decrypted-key'
        assert mock_kms.decrypt.called
        
    @patch('apps.core.services.secrets_service.boto3')
    def test_aws_secrets_manager_provider_calls_aws(self, mock_boto3):
        mock_sm = mock_boto3.client.return_value
        mock_sm.get_secret_value.return_value = {'SecretString': '{"SLACK_TOKEN": "xoxb-test"}'}
        
        provider = AWSSecretsManagerProvider(region='us-east-1')
        key = provider.get_key('SLACK_TOKEN')
        
        assert key == 'xoxb-test'
        assert mock_sm.get_secret_value.called

    @patch('google.cloud.secretmanager.SecretManagerServiceClient')
    def test_gcp_secrets_provider_calls_gcp(self, mock_gcp_client):
        # Setup: Mock GCP client and response
        mock_instance = mock_gcp_client.return_value
        mock_instance.access_secret_version.return_value.payload.data = b'gcp-decrypted-key'
        
        provider = GCPSecretsProvider(project_id='test-project')
        key = provider.get_key('test-secret')
        
        assert key == 'gcp-decrypted-key'
        assert mock_instance.access_secret_version.called

    @patch('azure.identity.DefaultAzureCredential')
    @patch('azure.keyvault.secrets.SecretClient')
    def test_azure_secrets_provider_calls_azure(self, mock_secret_client, mock_cred):
        mock_instance = mock_secret_client.return_value
        mock_secret = MagicMock()
        mock_secret.value = 'azure-decrypted-key'
        mock_instance.get_secret.return_value = mock_secret
        
        provider = AzureSecretsProvider(vault_url='https://test.vault.azure.net')
        key = provider.get_key('FIELD_ENCRYPTION_KEY')
        
        # Verify it normalized the underscore to hyphen
        mock_instance.get_secret.assert_called_with('FIELD-ENCRYPTION-KEY')
        assert key == 'azure-decrypted-key'

    def test_secrets_manager_delegates_to_provider(self):
        class MockProvider:
            def get_key(self, name):
                return f"mock-{name}"

        manager = SecretsManager(provider=MockProvider())
        assert manager.get_secret('DB_PASSWORD') == 'mock-DB_PASSWORD'
        assert manager.get_encryption_key('FIELD_KEY') == 'mock-FIELD_KEY'
