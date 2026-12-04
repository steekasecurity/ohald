import io
from unittest.mock import patch
import pytest
from rest_framework.test import APIClient
from ..factories import UserFactory, SystemFactory, CampaignFactory
import uuid

@pytest.mark.django_db
class TestUserAPI:
    def test_get_users(self):
        organization_id = uuid.uuid4()
        request_user = UserFactory(organization_id=organization_id, role='COMPANY_ADMIN')
        UserFactory.create_batch(3, organization_id=organization_id)
        UserFactory.create_batch(2, organization_id=uuid.uuid4())

        client = APIClient()
        client.force_authenticate(user=request_user)
        
        response = client.get('/api/users/')
        
        assert response.status_code == 200
        assert len(response.data) == 4

    def test_create_user(self):
        organization_id = uuid.uuid4()
        request_user = UserFactory(organization_id=organization_id, role='COMPANY_ADMIN')
        client = APIClient()
        client.force_authenticate(user=request_user)
        
        response = client.post('/api/users/', {'email': 'test@example.com', 'name': 'Test User', 'role': 'ANALYST', 'organization_id': str(organization_id), 'password': 'testpassword'})
        
        assert response.status_code == 201
        assert response.data['email'] == 'test@example.com'

    def test_get_me_does_not_return_sensitive_fields(self):
        user = UserFactory()
        client = APIClient()
        client.force_authenticate(user=user)
        
        response = client.get('/api/users/me/')
        
        assert response.status_code == 200
        assert 'password' not in response.data
        assert 'is_superuser' not in response.data
        assert 'is_staff' not in response.data
        assert 'groups' not in response.data
        assert 'user_permissions' not in response.data
        assert 'last_login' not in response.data

@pytest.mark.django_db
class TestSystemAPI:
    def test_get_systems(self):
        organization_id = uuid.uuid4()
        request_user = UserFactory(organization_id=organization_id, role='COMPANY_ADMIN')
        SystemFactory.create_batch(3, organization_id=organization_id)
        SystemFactory.create_batch(2, organization_id=uuid.uuid4())
        client = APIClient()
        client.force_authenticate(user=request_user)
        response = client.get('/api/systems/')
        assert response.status_code == 200
        assert len(response.data) == 3

@pytest.mark.django_db
class TestCampaignAPI:
    def test_get_campaigns(self):
        organization_id = uuid.uuid4()
        request_user = UserFactory(organization_id=organization_id, role='COMPANY_ADMIN')
        CampaignFactory.create_batch(3, organization_id=organization_id)
        CampaignFactory.create_batch(2, organization_id=uuid.uuid4())
        client = APIClient()
        client.force_authenticate(user=request_user)
        response = client.get('/api/campaigns/')
        assert response.status_code == 200
        assert len(response.data) == 3

    @patch('apps.systems.views.system.process_csv_task')
    def test_upload_csv(self, mock_task):
        organization_id = uuid.uuid4()
        request_user = UserFactory(organization_id=organization_id, role='COMPANY_ADMIN')
        system = SystemFactory(type='CSV', organization_id=organization_id)
        client = APIClient()
        client.force_authenticate(user=request_user)
        csv_file = io.StringIO('col1,col2\nval1,val2')
        csv_file.name = 'test.csv'
        response = client.post(f'/api/systems/{system.id}/upload_csv/', {'file': csv_file}, format='multipart')
        assert response.status_code == 200
        assert mock_task.delay.called

    @patch('apps.systems.services.sync_service.SyncService.sync_system')
    def test_sync_action(self, mock_sync):
        organization_id = uuid.uuid4()
        request_user = UserFactory(organization_id=organization_id, role='COMPANY_ADMIN')
        system = SystemFactory(type='SAAS', connector_type='AZURE_AD', organization_id=organization_id)
        client = APIClient()
        client.force_authenticate(user=request_user)
        response = client.post(f'/api/systems/{system.id}/sync/')
        assert response.status_code == 200
        assert mock_sync.called



