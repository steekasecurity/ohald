import os
import abc
import logging
from typing import Optional, Any
import boto3
from django.conf import settings

logger = logging.getLogger(__name__)

class BaseSecretsProvider(abc.ABC):
    """
    Abstract base class for all secrets providers (G23, G30).
    """
    @abc.abstractmethod
    def get_key(self, name: str) -> Optional[str]:
        """
        Retrieves a secret/key by name (P3).
        """
        pass

class EnvSecretsProvider(BaseSecretsProvider):
    """
    Provider that fetches keys from environment variables (Local Dev).
    """
    def get_key(self, name: str) -> Optional[str]:
        logger.info(f"Fetching key '{name}' from environment.")
        return os.environ.get(name)

class KMSSecretsProvider(BaseSecretsProvider):
    """
    Provider that fetches keys from AWS KMS.
    """
    def __init__(self, region: Optional[str] = None):
        self.region = region or os.environ.get('AWS_REGION', 'us-east-1')
        try:
            self.client = boto3.client('kms', region_name=self.region)
        except Exception as e:
            logger.error(f"Failed to initialize Boto3 KMS client: {e}")
            self.client = None

    def get_key(self, name: str) -> Optional[str]:
        """
        Decrypts a KMS key ARN or alias.
        """
        if not self.client:
            return None
            
        try:
            import base64

            raw = os.environ.get(f"{name}_CIPHERTEXT_B64") or os.environ.get(name) or name
            try:
                cipher_bytes = base64.b64decode(raw, validate=True)
            except Exception:
                cipher_bytes = raw.encode("utf-8")
            logger.info(f"Decrypting key '{name}' via AWS KMS.")
            response = self.client.decrypt(CiphertextBlob=cipher_bytes)
            plaintext = response.get('Plaintext')
            if isinstance(plaintext, bytes):
                return plaintext.decode('utf-8')
            return plaintext
        except Exception as e:
            logger.error(f"KMS Decryption failed for {name}: {e}")
            return None

class GCPSecretsProvider(BaseSecretsProvider):
    """
    Provider that fetches keys from GCP Secret Manager.
    """
    def __init__(self, project_id: Optional[str] = None):
        self.project_id = project_id or os.environ.get('GCP_PROJECT_ID')
        try:
            from google.cloud import secretmanager
            self.client = secretmanager.SecretManagerServiceClient()
        except Exception as e:
            logger.error(f"Failed to initialize GCP Secret Manager client: {e}")
            self.client = None

    def get_key(self, name: str) -> Optional[str]:
        """
        Fetches a secret from GCP.
        """
        if not self.client or not self.project_id:
            return None

        try:
            secret_path = f"projects/{self.project_id}/secrets/{name}/versions/latest"
            response = self.client.access_secret_version(request={"name": secret_path})
            return response.payload.data.decode("UTF-8")
        except Exception as e:
            logger.error(f"GCP Secret retrieval failed for {name}: {e}")
            return None

class AzureSecretsProvider(BaseSecretsProvider):
    """
    Provider that fetches keys from Azure Key Vault (Phase 7.1).
    """
    def __init__(self, vault_url: Optional[str] = None):
        self.vault_url = vault_url or os.environ.get('AZURE_KEYVAULT_URL')
        try:
            if self.vault_url:
                from azure.identity import DefaultAzureCredential
                from azure.keyvault.secrets import SecretClient
                credential = DefaultAzureCredential()
                self.client = SecretClient(vault_url=self.vault_url, credential=credential)
            else:
                self.client = None
        except Exception as e:
            logger.error(f"Failed to initialize Azure Key Vault client: {e}")
            self.client = None

    def get_key(self, name: str) -> Optional[str]:
        """
        Fetches a secret from Azure Key Vault.
        Note: Azure Key Vault secret names cannot contain underscores, they use hyphens.
        """
        if not self.client:
            return None

        try:
            # Normalize name (e.g. FIELD_ENCRYPTION_KEY -> FIELD-ENCRYPTION-KEY)
            azure_name = name.replace('_', '-')
            logger.info(f"Fetching secret '{azure_name}' from Azure Key Vault.")
            secret = self.client.get_secret(azure_name)
            return secret.value
        except Exception as e:
            logger.error(f"Azure Key Vault retrieval failed for {name}: {e}")
            return None

class AWSSecretsManagerProvider(BaseSecretsProvider):
    """
    Provider that fetches keys from AWS Secrets Manager (Phase 7.1).
    (Preferred over raw KMS for application configuration secrets).
    """
    def __init__(self, region: Optional[str] = None):
        self.region = region or os.environ.get('AWS_REGION', 'us-east-1')
        try:
            self.client = boto3.client('secretsmanager', region_name=self.region)
        except Exception as e:
            logger.error(f"Failed to initialize AWS Secrets Manager client: {e}")
            self.client = None

    def get_key(self, name: str) -> Optional[str]:
        if not self.client:
            return None
            
        try:
            logger.info(f"Fetching secret '{name}' via AWS Secrets Manager.")
            response = self.client.get_secret_value(SecretId=name)
            
            # AWS Secrets Manager usually stores JSON strings for app secrets, 
            # but can also store plain strings. 
            if 'SecretString' in response:
                import json
                try:
                    # If it's a JSON blob, try to extract the value by the name key
                    secret_dict = json.loads(response['SecretString'])
                    return secret_dict.get(name, response['SecretString'])
                except json.JSONDecodeError:
                    # If it's just a raw string
                    return response['SecretString']
            else:
                return response['SecretBinary'].decode('utf-8')
        except Exception as e:
            logger.error(f"AWS Secrets Manager retrieval failed for {name}: {e}")
            return None

class SecretsManager:
    """
    Orchestrates secret retrieval using the configured provider (G36).
    """
    def __init__(self, provider: Optional[BaseSecretsProvider] = None):
        self.provider = provider or self._get_default_provider()

    def _get_default_provider(self) -> BaseSecretsProvider:
        """
        Determines the provider based on the environment (G23).
        """
        kms_type = os.environ.get('KMS_TYPE', 'ENV').upper()
        
        if kms_type == 'AWS':
            # Phase 7.1: Prefer AWS Secrets Manager for config, fallback to KMS for raw keys if configured.
            if os.environ.get('USE_AWS_SECRETS_MANAGER', 'True') == 'True':
                return AWSSecretsManagerProvider()
            return KMSSecretsProvider()
        elif kms_type == 'GCP':
            return GCPSecretsProvider()
        elif kms_type == 'AZURE':
            return AzureSecretsProvider()
        
        return EnvSecretsProvider()

    def get_secret(self, secret_name: str, required: bool = True) -> Optional[str]:
        """
        Generic public interface to get any application secret (Phase 7.2).
        """
        secret = self.provider.get_key(secret_name)
        if not secret and required:
            raise ValueError(f"Failed to retrieve critical secret: {secret_name}")
        return secret

    def get_encryption_key(self, key_identifier: str = 'FIELD_ENCRYPTION_KEY') -> str:
        """
        Legacy wrapper for field encryption key.
        """
        return self.get_secret(key_identifier, required=True)
