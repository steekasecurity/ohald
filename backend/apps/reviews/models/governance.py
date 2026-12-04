"""Governance, Deprovisioning Gate, GlobalPolicy, and TemporalAccessGrant models."""

from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.models import TenantModel
from apps.systems.models import System
from apps.users.models import User
from .campaign import Recommendation


class PendingDeprovisioning(TenantModel):
    """Queue for campaign deprovisioning actions waiting for analyst approval."""

    history = HistoricalRecords()

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Approval"
        APPROVED = "APPROVED", "Approved for Execution"
        REJECTED = "REJECTED", "Rejected"
        EXECUTED = "EXECUTED", "Executed Successfully"
        FAILED = "FAILED", "Execution Failed"
        LOCKED_BY_GUARDRAIL = "LOCKED_BY_GUARDRAIL", "Locked: Bulk Threshold Exceeded"
        REMEDIATION_FAILED = "REMEDIATION_FAILED", "Reconciliation Failed"

    recommendation = models.OneToOneField(
        Recommendation, on_delete=models.CASCADE, related_name="deprovisioning_request"
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=50, choices=Status.choices, default=Status.PENDING)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deprovisioning_approvals",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    execution_log = models.JSONField(default=dict)

    def __str__(self) -> str:
        return f"Deprovisioning for {self.recommendation.user.email} ({self.status})"


class GlobalPolicy(TenantModel):
    """Represents a CISO-defined access guardrail or JML automation rule."""

    history = HistoricalRecords()

    class RuleType(models.TextChoices):
        DENY = "DENY", "Deny Access"
        MANDATORY = "MANDATORY", "Mandatory Access"
        BIRTHRIGHT = "BIRTHRIGHT", "Joiner/Mover Birthright Grant"
        LEAVER_REVOKE = "LEAVER_REVOKE", "Leaver Cross-System Kill-Switch"

    class EnforcementMode(models.TextChoices):
        DRY_RUN = "DRY_RUN", "Shadow Dry-Run (Plan Only)"
        REQUIRE_APPROVAL = "REQUIRE_APPROVAL", "Queue for Analyst Approval"
        AUTO_ENFORCE = "AUTO_ENFORCE", "Automatic Provisioning/Revocation"

    name = models.CharField(max_length=255)
    description = models.TextField(null=True, blank=True)
    rule_type = models.CharField(
        max_length=50, choices=RuleType.choices, default=RuleType.DENY
    )
    enforcement_mode = models.CharField(
        max_length=30,
        choices=EnforcementMode.choices,
        default=EnforcementMode.DRY_RUN,
    )

    target_system = models.ForeignKey(
        System, on_delete=models.CASCADE, null=True, blank=True
    )
    restricted_department = models.CharField(
        max_length=255, null=True, blank=True, help_text="Department to which this rule applies"
    )
    restricted_role = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Target role or IdP group (e.g. 'Admin' or 'eng-github@corp.com')",
    )
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"Policy: {self.name} ({self.rule_type} / {self.enforcement_mode})"


class TemporalAccessGrant(TenantModel):
    """Represents a temporary JIT access grant to a system for a user."""

    history = HistoricalRecords()

    class Status(models.TextChoices):
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending Approval"
        ACTIVE = "ACTIVE", "Active"
        DENIED = "DENIED", "Denied"
        EXPIRED = "EXPIRED", "Expired"
        REVOKED = "REVOKED", "Revoked"

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    system = models.ForeignKey(System, on_delete=models.CASCADE)
    access_level = models.CharField(max_length=255)
    justification = models.TextField()
    helpdesk_ticket_id = models.CharField(max_length=100, null=True, blank=True)
    granted_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="jit_approvals",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    remediation_verified = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"Temporal Grant: {self.user.email} -> {self.system.name} ({self.status})"
