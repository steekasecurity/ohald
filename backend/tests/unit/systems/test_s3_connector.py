import pytest
import json
import pandas as pd
import io
from unittest.mock import MagicMock
from apps.systems.services.connectors.s3_csv import S3CSVConnector
from apps.systems.models import System, SystemUser, SystemAccount

@pytest.fixture
def s3_system(db):
    return System.objects.create(
        name="S3 Audit Log",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.S3_CSV,
        credentials=json.dumps({"access_key": "test", "secret_key": "test"}),
        config={"bucket_name": "my-bucket", "file_key": "audit.csv"},
        status=System.SystemStatus.ACTIVE
    )

class TestS3CSVConnector:
    def test_sync_success(self, s3_system, mock_boto3):
        # Create a mock CSV content
        df = pd.DataFrame([
            {'name': 'Alice S3', 'email': 'alice@s3.com', 'user_id': 'u1', 'status': 'active', 'role': 'Admin'},
            {'name': 'Bob S3', 'email': 'bob@s3.com', 'user_id': 'u2', 'status': 'inactive', 'role': 'User'}
        ])
        csv_buffer = io.BytesIO()
        df.to_csv(csv_buffer, index=False)
        csv_content = csv_buffer.getvalue()

        # Mock S3 get_object
        mock_s3 = mock_boto3['client'].return_value
        mock_s3.get_object.return_value = {
            'Body': MagicMock(read=lambda: csv_content)
        }
        
        connector = S3CSVConnector(s3_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 2
        assert SystemUser.objects.filter(system=s3_system, email='alice@s3.com').exists()
        assert SystemUser.objects.get(email='bob@s3.com').status == 'inactive'
        assert SystemAccount.objects.filter(system=s3_system, account_id='s3://my-bucket/audit.csv').exists()

    def test_sync_failure_missing_config(self, s3_system):
        s3_system.config = {} # Empty config
        s3_system.save()
        
        connector = S3CSVConnector(s3_system)
        with pytest.raises(ValueError, match="Missing bucket_name"):
            connector.sync()
        s3_system.refresh_from_db()
        assert s3_system.status == System.SystemStatus.INACTIVE
