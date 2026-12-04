"""Immutable Django Admin configuration for AuditLog and tenant Webhooks."""

from django.contrib import admin

from .models import AuditLog, Webhook


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only admin view preserving cryptographic SHA-256 hash chain integrity."""

    list_display = ("timestamp", "event_type", "actor", "object_id", "outcome")
    list_filter = ("event_type", "outcome")
    search_fields = ("actor__email", "object_id", "event_type")
    readonly_fields = (
        "timestamp",
        "event_type",
        "actor",
        "content_type",
        "object_id",
        "outcome",
        "metadata",
        "previous_hash",
        "entry_hash",
        "organization_id",
    )

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Webhook)
class WebhookAdmin(admin.ModelAdmin):
    list_display = ("url", "organization_id")
