"""Detects HRIS attribute changes (Movers) and triggers tenant-scoped delta access reviews."""

import logging
from typing import Any, Dict, Optional

from django.db import transaction

from apps.reviews.models import Campaign, Recommendation
from apps.systems.models import SystemUser
from apps.users.models import User

logger = logging.getLogger(__name__)


class MoverDetectionService:
    """Evaluates HRIS department/title transitions within a single tenant boundary."""

    DR_ATTRIBUTES = ("department", "title")

    @transaction.atomic
    def handle_hris_update(
        self, user_email: str, new_data: Dict[str, Any], organization_id: Any = None
    ) -> None:
        """Compare incoming HRIS attributes with existing tenant User and trigger delta review."""
        qs = User.objects.filter(email__iexact=user_email, is_superuser=False).exclude(
            role=User.Role.GLOBAL_ADMIN
        )
        if organization_id is not None:
            qs = qs.filter(organization_id=organization_id)
        user = qs.first()
        if not user:
            logger.warning("HRIS sync for unknown or out-of-tenant user %s; skipping.", user_email)
            return

        old_dept = user.department
        old_title = user.title
        has_changed = False
        for attr in self.DR_ATTRIBUTES:
            new_val = new_data.get(attr)
            old_val = getattr(user, attr)
            if new_val and new_val != old_val:
                logger.info(
                    "MOVER DETECTED: User %s changed %s from '%s' to '%s'.",
                    user_email,
                    attr,
                    old_val,
                    new_val,
                )
                has_changed = True

        user.department = new_data.get("department", user.department)
        user.title = new_data.get("title", user.title)
        user.manager_email = new_data.get("manager_email", user.manager_email)
        user.save()

        if has_changed:
            self._trigger_delta_review(user, new_data, old_dept=old_dept, old_title=old_title)

    @transaction.atomic
    def _trigger_delta_review(
        self,
        user: User,
        new_data: Dict[str, Any],
        old_dept: Optional[str] = None,
        old_title: Optional[str] = None,
    ) -> Campaign:
        """Create a tenant-scoped micro-campaign for the user's manager to certify access."""
        prev_dept = old_dept if old_dept is not None else user.department
        prev_title = old_title if old_title is not None else user.title
        next_dept = new_data.get("department") or user.department
        next_title = new_data.get("title") or user.title

        campaign_name = f"Delta Review: {user.name} (Role Change)"
        campaign = Campaign.all_objects.create(
            name=campaign_name,
            organization_id=user.organization_id,
            status=Campaign.CampaignStatus.ACTIVE,
            total_users=1,
        )
        user_accounts = (
            SystemUser.all_objects.select_related("system")
            .filter(organization_id=user.organization_id, email__iexact=user.email)
            .exclude(system__is_system_of_truth=True)
        )
        reviewer = self._resolve_manager(user, new_data)
        for acc in user_accounts:
            campaign.target_systems.add(acc.system)
            Recommendation.all_objects.create(
                campaign=campaign,
                system=acc.system,
                user=user,
                user_email=user.email,
                user_id_external=acc.user_id,
                access_level=acc.role or "Standard Access",
                ai_action="REVOKE",
                ai_citation=(
                    f"Automated Delta Review: User moved from {prev_dept}/{prev_title} "
                    f"to {next_dept}/{next_title}."
                ),
                matching_evidence={
                    "system_id": acc.system.id,
                    "system_name": acc.system.name,
                    "email": user.email,
                    "source": "mover_detection",
                },
                reviewer=reviewer,
                organization_id=user.organization_id,
            )
        return campaign

    def _resolve_manager(self, user: User, new_data: Dict[str, Any]) -> Optional[User]:
        mgr_email = new_data.get("manager_email") or user.manager_email
        if mgr_email:
            mgr = User.objects.filter(
                organization_id=user.organization_id, email__iexact=mgr_email, is_active=True
            ).first()
            if mgr:
                return mgr
        return User.objects.filter(
            organization_id=user.organization_id,
            role__in=(User.Role.COMPANY_ADMIN, User.Role.ANALYST, User.Role.GLOBAL_ADMIN),
            is_active=True,
        ).first()
