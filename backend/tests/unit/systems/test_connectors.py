from django.test import TestCase
from unittest.mock import MagicMock
from apps.systems.models import System
from apps.systems.services.connectors.base import BaseConnector
from apps.systems.services.connectors.disconnected import DisconnectedConnector
from apps.systems.services.connector_factory import ConnectorFactory

class TestBaseConnector(TestCase):
    def test_abstract_methods(self):
        """
        Verify that BaseConnector cannot be instantiated directly
        and requires implementation of abstract methods.
        """
        with self.assertRaises(TypeError):
            BaseConnector(MagicMock())

class TestDisconnectedConnector(TestCase):
    def setUp(self):
        self.system = MagicMock(spec=System)
        self.system.name = "Test Disconnected System"
        self.connector = DisconnectedConnector(self.system)

    def test_sync_returns_skipped(self):
        result = self.connector.sync()
        self.assertEqual(result['status'], 'skipped')
        self.assertIn('push-based', result['message'])

    def test_test_connection_returns_true(self):
        self.assertTrue(self.connector.test_connection())

    def test_ingest_json_dict(self):
        data = {"user_id": "1", "email": "test@example.com"}
        result = self.connector.ingest(data, format='json')
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['items_processed'], 1)

    def test_ingest_json_list(self):
        data = [{"user_id": "1"}, {"user_id": "2"}]
        result = self.connector.ingest(data, format='json')
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['items_processed'], 2)
    
    def test_ingest_json_string(self):
        data = '[{"user_id": "1"}, {"user_id": "2"}]'
        result = self.connector.ingest(data, format='json')
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['items_processed'], 2)

    def test_ingest_csv_string(self):
        data = """user_id,email
1,test@example.com
2,test2@example.com"""
        result = self.connector.ingest(data, format='csv')
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['items_processed'], 2)

    def test_ingest_invalid_format(self):
        with self.assertRaises(ValueError):
            self.connector.ingest({}, format='xml')

class TestConnectorFactory(TestCase):
    def test_get_disconnected_connector(self):
        system = MagicMock(spec=System)
        system.connector_type = System.ConnectorType.DISCONNECTED
        connector = ConnectorFactory.get_connector(system)
        self.assertIsInstance(connector, DisconnectedConnector)

    def test_get_unsupported_connector(self):
        system = MagicMock(spec=System)
        system.connector_type = 'UNSUPPORTED_TYPE'
        with self.assertRaises(NotImplementedError):
            ConnectorFactory.get_connector(system)
