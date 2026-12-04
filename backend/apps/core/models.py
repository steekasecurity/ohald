import uuid
from django.db import models
from simple_history.models import HistoricalRecords
from .context import get_current_organization_id, is_deny_all_context


class TenantManager(models.Manager):
    """
    Manager to automatically filter querysets by the current organization context.
    Enforces default-deny on unauthenticated/unassigned HTTP requests while allowing
    Global Admins and internal workers/CLI scripts controlled visibility.
    """

    def get_queryset(self):
        queryset = super().get_queryset()
        if is_deny_all_context():
            return queryset.none()

        org_id = get_current_organization_id()
        if org_id:
            return queryset.filter(organization_id=org_id)

        return queryset


class Organization(models.Model):
    """
    Represents an organization (tenant) in the system.
    Stores org-level configurations.
    """

    history = HistoricalRecords()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    slack_notification_channel = models.CharField(
        max_length=50, null=True, blank=True, help_text="Default Slack channel for updates"
    )
    teams_notification_channel = models.CharField(
        max_length=255, null=True, blank=True, help_text="Default MS Teams channel URL or ID"
    )
    teams_tenant_id = models.CharField(
        max_length=100, null=True, blank=True, help_text="Azure/Teams Tenant ID"
    )
    teams_client_id = models.CharField(
        max_length=100, null=True, blank=True, help_text="MS Teams App Client ID"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.name


class TenantModel(models.Model):
    """
    Abstract base class for models that require organization-level isolation.
    Automatically inherits organization_id from active context or parent relations.
    """

    organization_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantManager()
    all_objects = models.Manager()

    def _infer_parent_organization_id(self):
        for attr in ("system", "campaign", "recommendation", "user", "sync_request", "source_hub"):
            if hasattr(self, f"{attr}_id") and getattr(self, f"{attr}_id", None):
                try:
                    related = getattr(self, attr, None)
                    if related is not None and getattr(related, "organization_id", None):
                        return related.organization_id
                except Exception:
                    continue
        return None

    def save(self, *args, **kwargs):
        if not self.organization_id:
            self.organization_id = (
                get_current_organization_id() or self._infer_parent_organization_id()
            )
        super().save(*args, **kwargs)

    class Meta:
        abstract = True
