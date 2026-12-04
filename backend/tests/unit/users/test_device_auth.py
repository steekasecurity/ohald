import pytest
import uuid
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from apps.users.models import DeviceCode

@pytest.mark.django_db
class TestDeviceCodeAuth:
    """
    Validation tests for Phase 17.2: CLI Enterprise Auth (Device Code Flow).
    """

    def test_request_device_code_returns_codes(self):
        api_client = APIClient()
        url = reverse('device-authorize') # To be implemented
        
        response = api_client.post(url)
        assert response.status_code == status.HTTP_200_OK
        
        data = response.json()
        assert 'device_code' in data
        assert 'user_code' in data
        assert 'verification_uri' in data
        
        # Verify stored in DB
        assert DeviceCode.objects.filter(user_code=data['user_code']).exists()

    def test_token_polling_returns_pending_until_authorized(self):
        api_client = APIClient()
        from django.utils import timezone
        from datetime import timedelta
        
        device = DeviceCode.objects.create(
            device_code="dev-123",
            user_code="USER-123",
            expires_at=timezone.now() + timedelta(minutes=5)
        )
        
        url = reverse('device-token') # To be implemented
        response = api_client.post(url, {'device_code': 'dev-123'})
        
        # RFC 8628 expects 400 with 'authorization_pending' error
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()['error'] == 'authorization_pending'

    def test_token_polling_returns_jwt_after_authorized(self, user_factory):
        user = user_factory.create()
        from django.utils import timezone
        from datetime import timedelta
        
        device = DeviceCode.objects.create(
            device_code="dev-456",
            user_code="USER-456",
            user=user,
            is_authorized=True,
            expires_at=timezone.now() + timedelta(minutes=5)
        )
        
        api_client = APIClient()
        url = reverse('device-token')
        response = api_client.post(url, {'device_code': 'dev-456'})
        
        assert response.status_code == status.HTTP_200_OK
        assert 'access' in response.json()
        assert 'refresh' in response.json()
