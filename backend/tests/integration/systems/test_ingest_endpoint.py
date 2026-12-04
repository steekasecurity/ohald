import uuid
from rest_framework.test import APITestCase
from rest_framework import status
from django.urls import reverse
from apps.systems.models import System
from apps.users.models import User


class TestIngestEndpoint(APITestCase):
    def setUp(self):
        self.org_id = uuid.uuid4()
        self.user = User.objects.create_user(
            email="ingest-admin@example.com",
            password="StrongIngestPassword!123",
            role="COMPANY_ADMIN",
            organization_id=self.org_id,
        )
        self.system = System.objects.create(
            name="Test System",
            type=System.SystemType.SAAS,
            status=System.SystemStatus.ACTIVE,
            connector_type=System.ConnectorType.DISCONNECTED,
            organization_id=self.org_id,
        )
        self.url = reverse('system-ingest', kwargs={'pk': self.system.pk})
        self.client.force_authenticate(user=self.user)

    def test_ingest_unauthenticated_rejected(self):
        self.client.force_authenticate(user=None)
        response = self.client.post(self.url, {"data": [], "format": "json"}, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_ingest_valid_json(self):
        payload = {
            "data": [{"user_id": "1", "email": "user1@example.com"}],
            "format": "json"
        }
        response = self.client.post(self.url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertEqual(response.data['items_processed'], 1)

    def test_ingest_valid_csv(self):
        csv_data = """user_id,email
1,user1@example.com"""
        payload = {
            "data": csv_data,
            "format": "csv"
        }
        response = self.client.post(self.url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertEqual(response.data['items_processed'], 1)

    def test_ingest_invalid_format(self):
        payload = {
            "data": [],
            "format": "xml"  # Not supported by serializer choice field
        }
        response = self.client.post(self.url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_ingest_missing_data(self):
        payload = {
            "format": "json"
        }
        response = self.client.post(self.url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
