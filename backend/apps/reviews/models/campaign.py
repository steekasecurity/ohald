"""Campaign, Recommendation, and CampaignSchedule models for access reviews."""

from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.models import TenantModel
from apps.systems.models import System
from apps.users.models import User


class Campaign(TenantModel):
    """Represents an enterprise access review campaign (full or privileged-only)."""

    history = HistoricalRecords()

    class CampaignStatus(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"

    class ReviewScope(models.TextChoices):
        ALL_ACCESS = "ALL_ACCESS", "All Access"
        PRIVILEGED_ONLY = "PRIVILEGED_ONLY", "Privileged Access Only"

    name = models.CharField(max_length=255)
    target_systems = models.ManyToManyField(System)
    total_users = models.IntegerField(default=0)
    status = models.CharField(
        max_length=50, choices=CampaignStatus.choices, default=CampaignStatus.DRAFT
    )
    review_scope = models.CharField(
        max_length=32,
        choices=ReviewScope.choices,
        default=ReviewScope.ALL_ACCESS,
    )
    metrics = models.JSONField(default=dict)
    report_url = models.URLField(null=True, blank=True)

    def __str__(self) -> str:
        return self.name


class Recommendation(TenantModel):
    """Represents an AI or deterministic access review recommendation."""

    history = HistoricalRecords()

    class AIAction(models.TextChoices):
        REVOKE = "REVOKE", "Revoke"
        APPROVE = "APPROVE", "Approve"
        DOWNGRADE = "DOWNGRADE", "Downgrade"
        GRANT = "GRANT", "Grant"

    class RecommendationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED_AI = "APPROVED_AI", "Approved by AI"
        APPROVED_MANUAL = "APPROVED_MANUAL", "Approved Manually"
        REJECTED = "REJECTED", "Rejected"
        PENDING_DEPROVISIONING = "PENDING_DEPROVISIONING", "Pending Deprovisioning"
        DEPROVISIONED = "DEPROVISIONED", "Access Removed"

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE)
    system = models.ForeignKey(
        System,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="recommendations",
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    user_email = models.EmailField(null=True, blank=True)
    access_level = models.CharField(max_length=255)
    is_privileged = models.BooleanField(default=False)
    ai_action = models.CharField(max_length=50, choices=AIAction.choices)
    ai_citation = models.TextField()
    matching_evidence = models.JSONField(null=True, blank=True)
    status = models.CharField(
        max_length=50,
        choices=RecommendationStatus.choices,
        default=RecommendationStatus.PENDING,
    )
    reviewer = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_reviews",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(
        null=True, blank=True, help_text="For temporary approvals"
    )

    remediation_verified = models.BooleanField(default=False)
    remediated_at = models.DateTimeField(null=True, blank=True)
    remediation_ticket_id = models.CharField(max_length=255, null=True, blank=True)
    user_id_external = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self) -> str:
        subject = self.user or self.user_email or self.user_id_external or "unknown"
        return f"{self.ai_action} access for {subject} in {self.campaign}"


class CampaignSchedule(TenantModel):
    """Represents an automated recurring schedule for review campaigns."""

    history = HistoricalRecords()

    class Frequency(models.TextChoices):
        DAILY = "DAILY", "Daily"
        WEEKLY = "WEEKLY", "Weekly"
        MONTHLY = "MONTHLY", "Monthly"
        QUARTERLY = "QUARTERLY", "Quarterly"
        SEMI_ANNUAL = "SEMI_ANNUAL", "Semi-Annual"

    name = models.CharField(max_length=255)
    frequency = models.CharField(max_length=50, choices=Frequency.choices)
    review_scope = models.CharField(
        max_length=32,
        choices=Campaign.ReviewScope.choices,
        default=Campaign.ReviewScope.ALL_ACCESS,
    )
    target_systems = models.ManyToManyField(System)
    last_run = models.DateTimeField(null=True, blank=True)
    next_run = models.DateTimeField()
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.name} ({self.frequency})"
