"""Campaign lifecycle, hybrid HRIS/SaaS review execution, and approval management."""

import logging
from typing import Any, Dict

from django.db import transaction
from django.utils import timezone

from apps.core.context import (
    clear_current_organization_id,
    get_current_organization_id,
    set_current_organization_id,
)
from apps.systems.models import System, SystemUser
from apps.systems.services.sync_service import SyncService

from ..models import Campaign, Recommendation
from .ai_review_service import AiReviewService
from .entitlement_extractor import extract_enriched_system_users
from .reviewer_assignment import (
    assign_campaign_reviewers,
    is_self_target_recommendation,
    notify_campaign_initiation,
)

logger = logging.getLogger(__name__)


class ReviewService:
    """Service orchestrating access review campaigns, approvals, and expiry sweeps."""

    def start_review(
        self,
        name: str,
        system_ids: list,
        requester: Any,
        review_scope: str = Campaign.ReviewScope.ALL_ACCESS,
    ) -> Campaign:
        """Start an access review campaign (full or privileged-only) across target systems."""
        prev_org = get_current_organization_id()
        org_id = getattr(requester, "organization_id", None) or prev_org
        if org_id is not None:
            set_current_organization_id(org_id)

        scope_val = (
            review_scope
            if review_scope in {c[0] for c in Campaign.ReviewScope.choices}
            else Campaign.ReviewScope.ALL_ACCESS
        )

        try:
            sync_service = SyncService()
            try:
                hris_system = System.objects.get(
                    is_system_of_truth=True, status=System.SystemStatus.ACTIVE
                )
            except System.MultipleObjectsReturned as exc:
                raise ValueError(
                    "Multiple systems marked as Source of Truth. Please fix configuration."
                ) from exc
            except System.DoesNotExist as exc:
                raise ValueError("No active System is marked as Source of Truth (HRIS).") from exc

            try:
                sync_service.sync_system(hris_system.id)
            except Exception as exc:
                logger.error("Sync failed for HRIS %s: %s", hris_system.name, exc)

            hris_data = list(
                SystemUser.objects.filter(system=hris_system).values(
                    "name", "email", "status", "department", "title", "role", "raw_data"
                )
            )

            target_systems = []
            for system_id in system_ids:
                try:
                    target_systems.append(System.objects.get(id=system_id))
                except System.DoesNotExist as exc:
                    raise ValueError(f"System ID {system_id} not found.") from exc

            with transaction.atomic():
                campaign = Campaign.objects.create(
                    name=name,
                    total_users=0,
                    status=Campaign.CampaignStatus.ACTIVE,
                    review_scope=scope_val,
                    organization_id=org_id,
                )
                campaign.target_systems.set(system_ids)

            notify_campaign_initiation(campaign)
            ai_service = AiReviewService()
            total_users = 0

            for system in target_systems:
                if system.connector_type == System.ConnectorType.DISCONNECTED:
                    req_id = getattr(requester, "id", None) or "SYSTEM"
                    try:
                        from apps.systems.services.sync_service import SystemSyncService

                        SystemSyncService().initiate_request(system.id, str(req_id))
                    except Exception as exc:
                        logger.error(
                            "Failed to initiate Slack request for %s: %s", system.name, exc
                        )
                else:
                    try:
                        sync_service.sync_system(system.id)
                    except Exception as exc:
                        logger.error("Sync failed for system %s: %s", system.id, exc)

                extracted_data = extract_enriched_system_users(system.id)
                if scope_val == Campaign.ReviewScope.PRIVILEGED_ONLY:
                    extracted_data = [u for u in extracted_data if u.get("is_privileged")]
                total_users += len(extracted_data)
                if extracted_data:
                    ai_service.conduct_access_review(
                        campaign.id, system.id, extracted_data, hris_data
                    )

            with transaction.atomic():
                assign_campaign_reviewers(campaign, hris_data, requester)
                self.refresh_campaign_metrics(campaign, total_users_override=total_users)
            return campaign
        finally:
            if prev_org is not None:
                set_current_organization_id(prev_org)
            else:
                clear_current_organization_id()

    @staticmethod
    def refresh_campaign_metrics(campaign: Campaign, total_users_override: int | None = None) -> None:
        """Recompute live summary counts stored in `campaign.metrics`."""
        qs = Recommendation.objects.filter(campaign=campaign)
        metrics = {
            "review_scope": campaign.review_scope,
            "revoke_count": qs.filter(ai_action="REVOKE").exclude(
                status__in=["APPROVED_MANUAL", "REJECTED"]
            ).count(),
            "downgrade_count": qs.filter(ai_action="DOWNGRADE").exclude(
                status__in=["APPROVED_MANUAL", "REJECTED"]
            ).count(),
            "privileged_count": qs.filter(is_privileged=True).count(),
            "pending_count": qs.filter(status="PENDING").count(),
        }
        campaign.metrics = metrics
        if total_users_override is not None:
            campaign.total_users = total_users_override
        else:
            campaign.total_users = qs.count()
        campaign.save(update_fields=["metrics", "total_users", "updated_at"])

    @transaction.atomic
    def approve_all(self, campaign: Campaign) -> None:
        """Bulk-mark non-privileged recommendations in a campaign as APPROVED_AI."""
        Recommendation.objects.filter(campaign=campaign, is_privileged=False).update(
            status="APPROVED_AI"
        )

    @transaction.atomic
    def create_recommendation(
        self, campaign: Campaign, user: Any, access_level: str, ai_action: str = "APPROVE", **kwargs: Any
    ) -> Recommendation:
        """Create a single Recommendation record for a campaign."""
        from .entitlement_extractor import is_privileged_entitlement

        return Recommendation.objects.create(
            campaign=campaign,
            user=user,
            user_email=getattr(user, "email", None),
            organization_id=campaign.organization_id,
            access_level=access_level,
            is_privileged=is_privileged_entitlement(access_level),
            ai_action=ai_action,
            **kwargs,
        )

    @transaction.atomic
    def batch_approve_verified(self, campaign_id: int, reviewer: Any) -> Dict[str, int]:
        """Bulk approve low-risk non-privileged 'APPROVE' findings (blocks rubber-stamping admins)."""
        base_qs = Recommendation.objects.filter(campaign_id=campaign_id)
        if getattr(reviewer, "role", "") not in ("GLOBAL_ADMIN", "COMPANY_ADMIN", "ANALYST"):
            base_qs = base_qs.filter(reviewer=reviewer)
        queryset = base_qs.filter(ai_action="APPROVE", status="PENDING", is_privileged=False)
        if getattr(reviewer, "email", None):
            queryset = queryset.exclude(user_email__iexact=reviewer.email)
        count = queryset.count()
        queryset.update(status="APPROVED_MANUAL", reviewed_at=timezone.now())
        remaining = base_qs.filter(status="PENDING").count()
        return {"approved_count": count, "remaining_exceptions": remaining}

    def get_all_recommendations(self):
        return Recommendation.objects.all()

    @transaction.atomic
    def approve_recommendation(
        self, recommendation_id: int, reviewer: Any, expires_at=None
    ) -> Recommendation:
        """Manually approve a recommendation with self-approval SoD enforcement."""
        rec = self.get_recommendation_by_id(recommendation_id)
        if is_self_target_recommendation(rec, reviewer):
            raise PermissionError("Separation of Duties: You cannot approve access for yourself.")
        role = getattr(reviewer, "role", "")
        is_admin_or_analyst = getattr(reviewer, "is_superuser", False) or role in (
            "GLOBAL_ADMIN",
            "COMPANY_ADMIN",
            "ANALYST",
        )
        if rec.reviewer and rec.reviewer != reviewer and not is_admin_or_analyst:
            raise PermissionError("You are not authorized to approve this recommendation.")
        if not rec.reviewer and not is_admin_or_analyst:
            raise PermissionError("You are not authorized to approve unassigned recommendations.")

        rec.status = "APPROVED_MANUAL"
        rec.reviewer = reviewer
        rec.reviewed_at = timezone.now()
        rec.expires_at = expires_at
        rec.save()
        return rec

    @transaction.atomic
    def sweep_expired_approvals(self) -> Dict[str, int]:
        """Queue deprovisioning for manual approvals whose exception expiry has elapsed."""
        from apps.reviews.services.deprovisioning.service import DeprovisioningService

        expired_recs = Recommendation.objects.filter(
            status="APPROVED_MANUAL", expires_at__lt=timezone.now()
        )
        deprovisioning_service = DeprovisioningService()
        count = 0
        for rec in expired_recs:
            rec.ai_action = "REVOKE"
            rec.ai_citation += (
                f"\n[SYSTEM] Temporary access expired on {rec.expires_at.strftime('%Y-%m-%d')}."
            )
            rec.save()
            deprovisioning_service.queue_deprovisioning(rec.id)
            count += 1
        return {"expired_count": count}

    def get_recommendation_by_id(self, recommendation_id: int) -> Recommendation:
        return Recommendation.objects.get(id=recommendation_id)
