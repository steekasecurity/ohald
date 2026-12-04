import pytest
from apps.audit.services import NotificationService
from ..factories import WebhookFactory

@pytest.mark.django_db
class TestNotificationService:
    def test_get_all_webhooks(self):
        WebhookFactory.create_batch(3)
        service = NotificationService()
        webhooks = service.get_all_webhooks()
        assert len(webhooks) == 3

    def test_create_webhook(self):
        service = NotificationService()
        webhook = service.create_webhook(url='https://example.com/webhook', events=['user.created'])
        assert webhook.url == 'https://example.com/webhook'

    def test_update_webhook(self):
        webhook = WebhookFactory()
        service = NotificationService()
        updated_webhook = service.update_webhook(webhook.id, url='https://new-example.com/webhook')
        assert updated_webhook.url == 'https://new-example.com/webhook'

    def test_delete_webhook(self):
        webhook = WebhookFactory()
        service = NotificationService()
        service.delete_webhook(webhook.id)
        with pytest.raises(webhook.__class__.DoesNotExist):
            service.get_webhook_by_id(webhook.id)
