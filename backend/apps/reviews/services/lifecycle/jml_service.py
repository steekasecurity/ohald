"""Unified Automated Joiner-Mover-Leaver (JML) Provisioning & Deprovisioning Engine."""

import logging
from typing import Any, Dict, List, Optional

from django.contrib.contenttypes.models import ContentType
from django.db import models, transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.reviews.models import GlobalPolicy, LifecycleAction
from apps.reviews.services.remediation.orchestrator import resolve_tenant_itsm_provider
from apps.systems.models import SystemUser
from apps.systems.services.connector_factory import ConnectorFactory
from apps.users.models import User
from apps.users.services.mover_detection_service import MoverDetectionService

logger = logging.getLogger(__name__)


class JMLAutomationService:
    """Orchestrates Birthright Joiner/Mover provisioning, Leaver revocations, and Shadow Dry-Runs."""

    BLAST_RADIUS_PERCENT = 10.0

    def _audit(self, action: LifecycleAction, event_type: str, outcome: str) -> None:
        AuditLog.all_objects.create(
            event_type=event_type,
            actor=action.approved_by,
            content_type=ContentType.objects.get_for_model(LifecycleAction),
            object_id=str(action.id),
            outcome=outcome,
            metadata={
                "user_email": action.user.email,
                "system": action.system.name,
                "action_type": action.action_type,
                "trigger": action.trigger,
                "access_level": action.access_level,
                "status": action.status,
                "dry_run": action.dry_run,
                "ticket_id": action.ticket_id,
            },
            organization_id=action.organization_id,
        )

    def _is_blast_radius_exceeded(self, org_id: Any) -> bool:
        total_active = User.objects.filter(organization_id=org_id, is_active=True).count()
        if total_active == 0:
            return False
        pending_revokes = LifecycleAction.all_objects.filter(
            organization_id=org_id,
            action_type=LifecycleAction.ActionType.REVOKE,
            status__in=[LifecycleAction.Status.PENDING_APPROVAL, LifecycleAction.Status.APPROVED],
        ).count()
        return ((pending_revokes / total_active) * 100.0) >= self.BLAST_RADIUS_PERCENT

    @transaction.atomic
    def process_hris_transition(
        self,
        user: User,
        is_new: bool,
        was_active: bool,
        old_department: Optional[str],
        old_title: Optional[str],
    ) -> Dict[str, Any]:
        """Evaluate Joiner, Mover, or Leaver transitions for an HRIS-updated User."""
        created_actions: List[LifecycleAction] = []
        result = {"joiner": 0, "mover": 0, "leaver": 0, "actions": created_actions}

        if not user.is_active:
            result["leaver"] = 1
            created_actions.extend(self.handle_leaver(user))
            return result

        if is_new or not was_active:
            result["joiner"] = 1
            created_actions.extend(self.handle_birthright_grants(user, LifecycleAction.Trigger.JOINER))
            return result

        dept_changed = bool(old_department and user.department and old_department != user.department)
        title_changed = bool(old_title and user.title and old_title != user.title)
        if dept_changed or title_changed:
            result["mover"] = 1
            MoverDetectionService()._trigger_delta_review(
                user, {"department": user.department, "title": user.title, "manager_email": user.manager_email}
            )
            if dept_changed:
                created_actions.extend(self.handle_birthright_grants(user, LifecycleAction.Trigger.MOVER))
        return result

    @transaction.atomic
    def handle_birthright_grants(self, user: User, trigger: str) -> List[LifecycleAction]:
        """Match active BIRTHRIGHT policies for user's department and plan/execute provisioning."""
        policies = GlobalPolicy.all_objects.select_related("target_system").filter(
            organization_id=user.organization_id,
            rule_type=GlobalPolicy.RuleType.BIRTHRIGHT,
            is_active=True,
            target_system__isnull=False,
        )
        dept_filter = models.Q(restricted_department__isnull=True) | models.Q(restricted_department="")
        if user.department:
            dept_filter |= models.Q(restricted_department__iexact=user.department)
        policies = policies.filter(dept_filter)

        actions: List[LifecycleAction] = []
        for policy in policies:
            assert policy.target_system is not None
            role = policy.restricted_role or "member"
            mode = policy.enforcement_mode
            action = LifecycleAction.all_objects.create(
                user=user,
                system=policy.target_system,
                policy=policy,
                action_type=LifecycleAction.ActionType.PROVISION,
                trigger=trigger,
                external_user_id=user.email,
                access_level=role,
                dry_run=(mode == GlobalPolicy.EnforcementMode.DRY_RUN),
                status=LifecycleAction.Status.PENDING_APPROVAL,
                reason=f"Birthright policy '{policy.name}' matched department '{user.department or 'ALL'}'",
                organization_id=user.organization_id,
            )
            self._dispatch_by_mode(action, mode, locked=False)
            actions.append(action)
        return actions

    @transaction.atomic
    def handle_leaver(self, user: User) -> List[LifecycleAction]:
        """Queue or execute cross-system revocations across all non-HRIS accounts for a terminated user."""
        policy = GlobalPolicy.all_objects.filter(
            organization_id=user.organization_id,
            rule_type=GlobalPolicy.RuleType.LEAVER_REVOKE,
            is_active=True,
        ).first()
        mode = policy.enforcement_mode if policy else GlobalPolicy.EnforcementMode.DRY_RUN
        accounts = (
            SystemUser.all_objects.select_related("system")
            .filter(organization_id=user.organization_id, email__iexact=user.email)
            .exclude(system__is_system_of_truth=True)
        )
        locked = self._is_blast_radius_exceeded(user.organization_id)
        actions: List[LifecycleAction] = []

        for acc in accounts:
            if acc.status and acc.status.lower() in {"terminated", "suspended", "disabled", "inactive"}:
                continue
            action = LifecycleAction.all_objects.create(
                user=user,
                system=acc.system,
                policy=policy,
                action_type=LifecycleAction.ActionType.REVOKE,
                trigger=LifecycleAction.Trigger.LEAVER,
                external_user_id=acc.user_id,
                access_level="__ACCOUNT__",
                dry_run=(mode == GlobalPolicy.EnforcementMode.DRY_RUN),
                status=LifecycleAction.Status.PENDING_APPROVAL,
                reason=f"HRIS termination kill-switch for {user.email}",
                organization_id=user.organization_id,
            )
            self._dispatch_by_mode(action, mode, locked=locked)
            actions.append(action)
        return actions

    def _dispatch_by_mode(self, action: LifecycleAction, mode: str, locked: bool) -> None:
        kind = action.action_type.lower()
        if mode == GlobalPolicy.EnforcementMode.DRY_RUN:
            connector = ConnectorFactory.get_connector(action.system)
            fn = connector.provision_access if action.action_type == "PROVISION" else connector.revoke_access
            action.status = LifecycleAction.Status.DRY_RUN_PLANNED
            action.execution_log = fn(action.external_user_id, action.access_level, dry_run=True)
            action.save()
            self._audit(action, f"lifecycle.{kind}.dry_run", AuditLog.Outcome.SUCCESS)
        elif locked:
            action.status = LifecycleAction.Status.LOCKED_BY_GUARDRAIL
            action.save()
            self._audit(action, f"lifecycle.{kind}.locked", AuditLog.Outcome.SUCCESS)
        elif mode == GlobalPolicy.EnforcementMode.AUTO_ENFORCE:
            action.status = LifecycleAction.Status.APPROVED
            action.save()
            self.execute_action(action.id)
            action.refresh_from_db()
        else:
            self._audit(action, f"lifecycle.{kind}.queued", AuditLog.Outcome.SUCCESS)

    @transaction.atomic
    def approve_action(self, action_id: int, analyst: User) -> LifecycleAction:
        """Approve a pending or guardrail-locked LifecycleAction for technical execution."""
        action = LifecycleAction.all_objects.get(id=action_id)
        action.status = LifecycleAction.Status.APPROVED
        action.dry_run = False
        action.approved_by = analyst
        action.approved_at = timezone.now()
        action.save()
        self._audit(action, "lifecycle.action.approved", AuditLog.Outcome.SUCCESS)
        return action

    @transaction.atomic
    def execute_action(self, action_id: int) -> LifecycleAction:
        """Execute an APPROVED LifecycleAction via ConnectorFactory, escalating manual apps to Jira."""
        action = LifecycleAction.all_objects.select_related("user", "system").get(id=action_id)
        if action.status != LifecycleAction.Status.APPROVED:
            raise PermissionError("Lifecycle action must be APPROVED before live execution.")

        connector = ConnectorFactory.get_connector(action.system)
        fn = connector.provision_access if action.action_type == "PROVISION" else connector.revoke_access
        res = fn(action.external_user_id, action.access_level, dry_run=False)

        action.execution_log = res
        action.executed_at = timezone.now()
        kind = action.action_type.lower()

        if res.get("status") == "success":
            action.status = LifecycleAction.Status.EXECUTED
            action.save()
            self._audit(action, f"lifecycle.{kind}.executed", AuditLog.Outcome.SUCCESS)
        elif res.get("status") == "manual_required":
            provider = resolve_tenant_itsm_provider(action.organization_id)
            action.ticket_id = provider.create_ticket(
                summary=f"Manual {action.action_type}: {action.user.email} on {action.system.name}",
                description=f"Trigger: {action.trigger}\nRole: {action.access_level}\nReason: {action.reason}",
            )
            action.status = LifecycleAction.Status.ESCALATED_TO_JIRA
            action.save()
            self._audit(action, f"lifecycle.{kind}.escalated", AuditLog.Outcome.SUCCESS)
        else:
            action.status = LifecycleAction.Status.FAILED
            action.save()
            self._audit(action, f"lifecycle.{kind}.failed", AuditLog.Outcome.FAILURE)
        return action
