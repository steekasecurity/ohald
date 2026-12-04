from urllib.parse import unquote
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase


class CoreAPITests(APITestCase):

    def test_api_endpoints_view_returns_correct_data(self):
        """
        Ensure the API discovery endpoint returns a successful response with the expected structure.
        """
        url = reverse('api-endpoints')
        response = self.client.get(url)

        # 1. Check for a successful response
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # 2. Check that the top-level structure is correct
        self.assertIn('success', response.data)
        self.assertIn('data', response.data)
        self.assertTrue(response.data['success'])

        endpoints = response.data['data']

        # 3. Check for the presence of a few key endpoints
        self.assertIn('login', endpoints)
        self.assertIn('users', endpoints)
        self.assertIn('user', endpoints)
        self.assertIn('systems', endpoints)

        # 4. Check that the URLs are origin-agnostic relative paths (safe behind Nginx :8080 + CSP 'self')
        self.assertEqual(endpoints['login'], '/api/users/login/')
        self.assertEqual(endpoints['users'], '/api/users/')
        self.assertEqual(endpoints['system'], '/api/systems/{pk}/')

    def test_endpoint_view_is_publicly_accessible(self):
        """
        Ensure the endpoint does not require authentication.
        (APITestCase client is unauthenticated by default)
        """
        url = reverse('api-endpoints')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)