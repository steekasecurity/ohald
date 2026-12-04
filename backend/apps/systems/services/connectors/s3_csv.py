import json
import logging
import boto3
import pandas as pd
import io
from typing import Dict, Any, List
from django.utils import timezone
from apps.systems.models import System, SystemUser, SystemAccount
from .base import BaseConnector

logger = logging.getLogger(__name__)

class S3CSVConnector(BaseConnector):
    """
    S3 CSV Connector implementation.
    Fetches a CSV file from an S3 bucket and synchronizes users.
    Useful for 'disconnected' systems that export data to S3.
    """

    def __init__(self, system: System):
        super().__init__(system)
        try:
            self.credentials = json.loads(self.system.credentials)
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON credentials for system {self.system.name}")
            self.credentials = {}
        
        self.access_key = self.credentials.get('access_key') or self.credentials.get('aws_access_key_id')
        self.secret_key = self.credentials.get('secret_key') or self.credentials.get('aws_secret_access_key')
        self.session_token = self.credentials.get('session_token') or self.credentials.get('aws_session_token')
        self.region = self.system.config.get('region', 'us-east-1')
        self.bucket = self.system.config.get('bucket_name')
        self.file_key = self.system.config.get('file_key')

    def _get_client(self):
        if not (self.access_key and self.secret_key):
            raise ValueError("Explicit AWS access_key and secret_key are required for S3CSVConnector (ambient host IAM role forbidden).")
        return boto3.client(
            's3',
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            aws_session_token=self.session_token,
            region_name=self.region,
        )

    def test_connection(self) -> bool:
        if not self.bucket or not self.file_key:
            return False
        try:
            client = self._get_client()
            client.head_object(Bucket=self.bucket, Key=self.file_key)
            return True
        except Exception as e:
            logger.error(f"S3 connection test failed for {self.system.name}: {e}")
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        if not self.bucket or not self.file_key:
            raise ValueError("Missing bucket_name or file_key in config")

        stats = {
            "users_synced": 0,
            "groups_synced": 0,
            "access_records_synced": 0
        }

        # 1. Fetch the file
        client = self._get_client()
        response = client.get_object(Bucket=self.bucket, Key=self.file_key)
        csv_content = response['Body'].read()
        
        # 2. Parse CSV
        df = pd.read_csv(io.BytesIO(csv_content))
        
        # 3. Register SystemAccount
        account = self.registry.register_account(
            system=self.system,
            account_id=f"s3://{self.bucket}/{self.file_key}",
            name=f"S3 File: {self.file_key}"
        )

        # 4. Sync Users
        # We expect columns like: name, email, user_id, status, role
        for _, row in df.iterrows():
            email = str(row.get('email', '')).lower().strip()
            if not email:
                continue

            user_id = str(row.get('user_id', email))
            
            self.registry.register_user(
                system=self.system,
                account=account,
                user_id=user_id,
                name=row.get('name', email),
                email=email,
                status=str(row.get('status', 'active')).lower(),
                raw_data=row.to_dict()
            )
            stats["users_synced"] += 1

        return stats

    def ingest(self, data: Any) -> Dict[str, Any]:
        raise NotImplementedError("S3 CSV connector does not support direct ingestion.")
