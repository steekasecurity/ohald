"""LifecycleAction model tracking Joiner, Mover, Leaver, and Policy provisioning/revocation."""

from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.models import TenantModel
from apps.systems.models import System
from apps.users.models import User
from .governance import GlobalPolicy


class LifecycleAction(TenantModel):
    """Tracks automated or analyst-gated JML provisioning and deprovisioning operations."""

    history = HistoricalRecords()

    class ActionType(models.TextChoices):
        PROVISION = "PROVISION", "Provision Access"
        REVOKE = "REVOKE", "Revoke Access"

    class Trigger(models.TextChoices):
        JOINER = "JOINER", "New Hire (Joiner)"
        MOVER = "MOVER", "Role/Department Change (Mover)"
        LEAVER = "LEAVER", "Termination/Offboarding (Leaver)"
        CAMPAIGN = "CAMPAIGN", "Access Review Campaign"
        POLICY = "POLICY", "Manual/Policy Trigger"

    class Status(models.TextChoices):
        DRY_RUN_PLANNED = "DRY_RUN_PLANNED", "Shadow Dry-Run Planned"
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending Analyst Approval"
        APPROVED = "APPROVED", "Approved for Execution"
        EXECUTED = "EXECUTED", "Executed Successfully"
        RECONCILED = "RECONCILED", "Verified Reconciled"
        ESCALATED_TO_JIRA = "ESCALATED_TO_JIRA", "Escalated to ITSM Ticket"
        LOCKED_BY_GUARDRAIL = "LOCKED_BY_GUARDRAIL", "Locked: Blast-Radius Guardrail"
        REJECTED = "REJECTED", "Rejected"
        FAILED = "FAILED", "Execution Failed"

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="lifecycle_actions"
    )
    system = models.ForeignKey(
        System, on_delete=models.CASCADE, related_name="lifecycle_actions"
    )
    policy = models.ForeignKey(
        GlobalPolicy,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lifecycle_actions",
    )
    action_type = models.CharField(max_length=20, choices=ActionType.choices)
    trigger = models.CharField(max_length=20, choices=Trigger.choices)
    external_user_id = models.CharField(max_length=255)
    access_level = models.CharField(max_length=255, default="member")
    status = models.CharField(
        max_length=30, choices=Status.choices, default=Status.DRY_RUN_PLANNED
    )
    dry_run = models.BooleanField(default=True)
    reason = models.TextField(blank=True, default="")
    ticket_id = models.CharField(max_length=100, null=True, blank=True)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_lifecycle_actions",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    executed_at = models.DateTimeField(null=True, blank=True)
    execution_log = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.action_type} ({self.trigger}): {self.user.email} -> {self.system.name} [{self.status}]"
