import pytest
from apps.audit.services import AuditService, NotificationService
from ..factories import WebhookFactory, UserFactory
from django.contrib.contenttypes.models import ContentType

@pytest.mark.django_db
class TestAuditService:
    def test_log_event(self):
        user = UserFactory()
        AuditService.log(
            actor=user,
            event_type='test_event',
            target=user,
            metadata={'test': 'data'}
        )
        from apps.audit.models import AuditLog
        assert AuditLog.objects.count() == 1
        log = AuditLog.objects.first()
        assert log.actor == user
        assert log.event_type == 'test_event'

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
