"""Tenant-isolated Slack sync request and AI extraction verification models."""

from django.conf import settings
from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.models import TenantModel
from .system import System


class SystemSyncRequest(TenantModel):
    """Tracks the state of a Slack evidence collection conversation for an external system."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"
        CANCELLED = "CANCELLED", "Cancelled"

    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name="sync_requests")
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="system_sync_requests",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    thread_ts = models.CharField(max_length=50, null=True, blank=True)
    channel_id = models.CharField(max_length=50, null=True, blank=True)
    retry_count = models.IntegerField(default=0)
    reminder_count = models.IntegerField(default=0)
    last_reminded_at = models.DateTimeField(null=True, blank=True)
    feedback_text = models.TextField(null=True, blank=True)

    history = HistoricalRecords()

    def __str__(self) -> str:
        return f"Sync Request for {self.system.name} ({self.status})"


class ExtractionVerification(TenantModel):
    """Staged AI-extracted evidence awaiting Security Analyst human verification."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Verification"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    sync_request = models.ForeignKey(
        SystemSyncRequest, on_delete=models.CASCADE, related_name="verifications"
    )
    evidence_url = models.URLField(max_length=1000, null=True, blank=True)
    extracted_data = models.JSONField()
    metadata = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    verified_at = models.DateTimeField(null=True, blank=True)

    history = HistoricalRecords()

    def __str__(self) -> str:
        return f"Verification for {self.sync_request.system.name} ({self.status})"
