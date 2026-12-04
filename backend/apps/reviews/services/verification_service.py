import logging
from django.utils import timezone
from ..models import Campaign, Recommendation
from apps.systems.services.sync_service import SyncService
from apps.systems.models import SystemUser

logger = logging.getLogger(__name__)

class VerificationService:
    """
    Service for verifying that recommended remediations (e.g., revocations) 
    have been carried out in the target systems.
    """

    def verify_campaign_remediation(self, campaign_id: int):
        """
        Verifies remediation for all REVOKE recommendations in a campaign.
        """
        try:
            campaign = Campaign.objects.get(id=campaign_id)
            
            # 1. Trigger fresh sync for all target systems
            sync_service = SyncService()
            for system in campaign.target_systems.all():
                logger.info(f"Triggering sync for system {system.name} to verify remediation.")
                sync_service.sync_system(system.id)

            # 2. Find all REVOKE recommendations that were approved
            revocations = Recommendation.objects.filter(
                campaign=campaign,
                ai_action=Recommendation.AIAction.REVOKE,
                status__in=[
                    Recommendation.RecommendationStatus.APPROVED_AI, 
                    Recommendation.RecommendationStatus.APPROVED_MANUAL
                ]
            )

            for rec in revocations:
                subject_email = (
                    rec.user.email
                    if getattr(rec, "user", None)
                    else (rec.user_email or "")
                )
                evidence_sys_id = (rec.matching_evidence or {}).get("system_id")
                if rec.system_id:
                    target_qs = SystemUser.objects.filter(system_id=rec.system_id)
                elif evidence_sys_id:
                    target_qs = SystemUser.objects.filter(system_id=evidence_sys_id)
                else:
                    target_qs = SystemUser.objects.filter(system__in=campaign.target_systems.all())

                qs = target_qs.exclude(
                    status__in=[
                        "inactive",
                        "INACTIVE",
                        "suspended",
                        "SUSPENDED",
                        "disabled",
                        "DISABLED",
                        "terminated",
                        "TERMINATED",
                    ]
                )
                if subject_email:
                    active_access = qs.filter(email__iexact=subject_email)
                elif rec.user_id_external:
                    active_access = qs.filter(user_id=rec.user_id_external)
                else:
                    continue

                if not active_access.exists():
                    rec.remediation_verified = True
                    rec.remediated_at = timezone.now()
                    rec.save()
                    logger.info(
                        "Remediation verified for %s in campaign %s",
                        subject_email or rec.user_id_external,
                        campaign.name,
                    )
                else:
                    logger.warning(
                        "Remediation NOT verified for %s in campaign %s. Active access still exists.",
                        subject_email or rec.user_id_external,
                        campaign.name,
                    )

        except Campaign.DoesNotExist:
            logger.error(f"Campaign {campaign_id} not found.")
        except Exception as e:
            logger.error(f"Verification failed for campaign {campaign_id}: {e}", exc_info=True)
            raise e
