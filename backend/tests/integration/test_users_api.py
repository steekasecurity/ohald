from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from apps.users.models import User
from tests.factories import UserFactory

class UserAPITests(APITestCase):
    def setUp(self):
        """Set up a user for tests."""
        self.password = 'strong-test-password'
        self.user = UserFactory()
        # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
        self.user.set_password(self.password)
        self.user.save()

    def test_login_action_success(self):
        """
        Ensure a user can log in and the response format is correct.
        """
        url = reverse('user-login')
        data = {
            'email': self.user.email,
            'password': self.password
        }
        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('success', response.data)
        self.assertTrue(response.data['success'])
        self.assertIn('message', response.data)
        self.assertIn('data', response.data)
        
        login_data = response.data['data']

        self.assertIn('token', login_data)
        self.assertIn('user', login_data)
        self.assertIn('featureFlags', login_data)
        self.assertIn('requiresMFA', login_data)
        self.assertEqual(login_data['user']['email'], self.user.email)
        self.assertIsInstance(login_data['featureFlags'], dict)
        self.assertIs(login_data['requiresMFA'], False)

    def test_login_action_failure(self):
        """
        Ensure login fails with incorrect credentials.
        """
        url = reverse('user-login')
        data = {
            'email': self.user.email,
            'password': 'wrong-password'
        }
        response = self.client.post(url, data, format='json')
        # Based on the serializer logic, it will raise a validation error, which results in a 400.
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_me_action_success(self):
        """
        Ensure the 'me' endpoint returns the correct user data and response format.
        """
        url = reverse('user-me')
        self.client.force_authenticate(user=self.user)
        response = self.client.get(url, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('success', response.data)
        self.assertTrue(response.data['success'])
        self.assertIn('data', response.data)
        user_data = response.data['data']
        self.assertEqual(user_data['email'], self.user.email)

    def test_feature_flags_action_success(self):
        """
        Ensure the feature-flags endpoint returns the correct structure.
        """
        url = reverse('feature-flag-list')
        self.client.force_authenticate(user=self.user)
        response = self.client.get(url, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('success', response.data)
        self.assertTrue(response.data['success'])
        self.assertIn('data', response.data)
        self.assertIsInstance(response.data['data'], dict)

    def test_feature_flags_action_unauthenticated(self):
        """
        Ensure the feature-flags endpoint is protected.
        """
        url = reverse('feature-flag-list')
        response = self.client.get(url, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


    def test_me_action_unauthenticated(self):
        """
        Ensure the 'me' endpoint is protected against unauthenticated requests.
        """
        url = reverse('user-me')
        response = self.client.get(url, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_list_users(self):
        """
        Ensure we can list all users.
        """
        user = UserFactory()
        self.client.force_authenticate(user=user)
        url = reverse('user-list')
        response = self.client.get(url, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
