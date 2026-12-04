"""Slack-based disconnected system evidence collection and analyst verification service."""

import logging
from typing import Dict, List

from django.db import transaction
from django.utils import timezone

from ..models import ExtractionVerification, System, SystemSyncRequest, SystemUser
from .slack_evidence_extractor import extract_slack_submission_evidence

logger = logging.getLogger(__name__)


class SystemSyncService:
    """Orchestrates Slack thread evidence requests, extraction staging, and review evaluation."""

    def __init__(self) -> None:
        from . import sync_service

        self.slack_service = sync_service.SlackService()

    def initiate_request(self, system_id: int, requester_id: str) -> SystemSyncRequest:
        """Initiate a new access evidence request for a system owner via Slack."""
        system = System.objects.get(id=system_id)
        target_id = system.system_owner_slack_id or (system.config or {}).get(
            "system_owner_slack_id"
        )
        if not target_id and system.system_owner_email:
            target_id = self.slack_service.lookup_user_by_email(system.system_owner_email) or (
                f"owner:{system.system_owner_email}"
            )
        if not target_id:
            raise ValueError(f"System {system.name} has no Slack channel or owner email configured.")

        sync_request = SystemSyncRequest.objects.create(
            system=system,
            organization_id=system.organization_id,
            requester_id=str(requester_id),
            status=SystemSyncRequest.Status.PENDING,
            channel_id=target_id,
        )
        try:
            message = (
                f"Hello! An access review has been initiated for *{system.name}*.\n\n"
                f"Please reply in this thread with a **CSV export**, a **screenshot**, "
                f"or a **pasted list of user emails and roles**."
            )
            response = self.slack_service.send_message(channel=target_id, text=message)
            sync_request.thread_ts = response.get("ts")
            sync_request.save(update_fields=["thread_ts"])
            return sync_request
        except Exception as exc:
            sync_request.status = SystemSyncRequest.Status.FAILED
            sync_request.save(update_fields=["status"])
            raise exc

    def process_slack_submission(
        self, files: List[Dict], text_content: str, thread_ts: str
    ) -> None:
        """Process Slack reply evidence and stage for Security Analyst verification."""
        try:
            sync_request = SystemSyncRequest.all_objects.select_related("system").get(
                thread_ts=thread_ts
            )
            all_users_data, analysis_metadata = extract_slack_submission_evidence(
                self.slack_service, files, text_content, sync_request
            )
            if all_users_data:
                with transaction.atomic():
                    ExtractionVerification.all_objects.create(
                        sync_request=sync_request,
                        organization_id=sync_request.organization_id,
                        evidence_url=files[0].get("url_private_download") if files else None,
                        extracted_data=all_users_data,
                        metadata=analysis_metadata,
                    )
                    stale_warning = (
                        "\nWARNING: Stale Evidence detected (screenshot appears to be from an older date)."
                        if analysis_metadata.get("is_stale")
                        else ""
                    )
                    self.slack_service.send_message(
                        channel=sync_request.channel_id,
                        text=(
                            f"Received {len(all_users_data)} user entries.{stale_warning}\n"
                            f"Queued for analyst verification in Ohlad."
                        ),
                        thread_ts=sync_request.thread_ts,
                    )
            elif analysis_metadata.get("ai_disabled"):
                self.slack_service.send_message(
                    channel=sync_request.channel_id,
                    text=(
                        "Screenshot vision parsing is disabled on this server (AI_PROVIDER=none). "
                        "Please upload a CSV file or paste the user emails directly in this thread."
                    ),
                    thread_ts=sync_request.thread_ts,
                )
        except Exception as exc:
            logger.error("Error processing Slack evidence submission: %s", exc)
            sync_req = SystemSyncRequest.all_objects.filter(thread_ts=thread_ts).first()
            if sync_req:
                sync_req.status = SystemSyncRequest.Status.FAILED
                sync_req.save(update_fields=["status"])
                self.slack_service.send_message(
                    channel=sync_req.channel_id,
                    text="Unable to parse submitted evidence. Please upload a CSV or paste user emails.",
                    thread_ts=thread_ts,
                )

    def send_reminder(self, request_id: int) -> None:
        """Send reminder for a pending Slack sync request or escalate after 3 attempts."""
        sync_request = SystemSyncRequest.all_objects.select_related("system").filter(
            id=request_id, status=SystemSyncRequest.Status.PENDING
        ).first()
        if not sync_request:
            return
        if max(sync_request.reminder_count, sync_request.retry_count) >= 3:
            sync_request.status = SystemSyncRequest.Status.FAILED
            sync_request.save(update_fields=["status"])
            self.slack_service.send_message(
                channel=sync_request.channel_id,
                text="AUDIT ALERT: Sync request failed after 3 unanswered reminders. Escalating to Security.",
                thread_ts=sync_request.thread_ts,
            )
            return
        self.slack_service.send_message(
            channel=sync_request.channel_id,
            text=f"Reminder: we still need the user list for *{sync_request.system.name}*.",
            thread_ts=sync_request.thread_ts,
        )
        sync_request.reminder_count += 1
        sync_request.retry_count += 1
        sync_request.last_reminded_at = timezone.now()
        sync_request.save(update_fields=["reminder_count", "retry_count", "last_reminded_at"])

    def send_feedback(self, request_id: int, extracted_count: int) -> None:
        """Send completion confirmation to the system owner in Slack."""
        sync_request = SystemSyncRequest.all_objects.filter(id=request_id).first()
        if not sync_request:
            return
        message = f"EVIDENCE PROCESSED: Successfully extracted {extracted_count} user records. Thank you!"
        self.slack_service.send_message(
            channel=sync_request.channel_id, text=message, thread_ts=sync_request.thread_ts
        )
        sync_request.feedback_text = message
        sync_request.save(update_fields=["feedback_text"])

    def confirm_verification(self, verification_id: int, user) -> None:
        """Commit staged Slack extraction data and evaluate active campaigns targeting the system."""
        verification = ExtractionVerification.objects.select_related(
            "sync_request__system"
        ).get(id=verification_id)
        if verification.status != ExtractionVerification.Status.PENDING:
            raise ValueError("This extraction has already been processed.")

        with transaction.atomic():
            system = verification.sync_request.system
            seen_emails: set[str] = set()
            extracted_count = 0
            for user_data in verification.extracted_data:
                raw_email = user_data.get("email") or user_data.get("Email")
                if not raw_email:
                    continue
                email = str(raw_email).strip().lower()
                seen_emails.add(email)
                SystemUser.all_objects.update_or_create(
                    system=system,
                    user_id=str(user_data.get("user_id") or email),
                    defaults={
                        "organization_id": system.organization_id,
                        "name": user_data.get("name") or user_data.get("Name") or email,
                        "email": email,
                        "role": user_data.get("role") or user_data.get("Role") or "User",
                        "status": "active",
                        "raw_data": user_data,
                    },
                )
                extracted_count += 1

            if seen_emails:
                SystemUser.all_objects.filter(system=system).exclude(email__in=seen_emails).delete()

            system.last_sync = timezone.now()
            system.status = System.SystemStatus.ACTIVE
            system.save(update_fields=["last_sync", "status"])

            verification.status = ExtractionVerification.Status.APPROVED
            verification.verified_by = user
            verification.verified_at = timezone.now()
            verification.save()

            sync_request = verification.sync_request
            sync_request.status = SystemSyncRequest.Status.COMPLETED
            sync_request.save(update_fields=["status"])
            try:
                self.send_feedback(sync_request.id, extracted_count)
            except Exception as exc:
                logger.warning("Could not deliver Slack feedback on verification %s: %s", verification.id, exc)
            self._evaluate_open_campaigns_for_system(system, user)

    @staticmethod
    def _evaluate_open_campaigns_for_system(system: System, actor) -> None:
        """Evaluate any ACTIVE campaigns targeting `system` once Slack evidence is approved."""
        from apps.reviews.models import Campaign
        from apps.reviews.services.ai_review_service import AiReviewService
        from apps.reviews.services.entitlement_extractor import extract_enriched_system_users
        from apps.reviews.services.review_service import ReviewService
        from apps.reviews.services.reviewer_assignment import assign_campaign_reviewers

        open_campaigns = list(
            Campaign.objects.filter(
                organization_id=system.organization_id,
                status=Campaign.CampaignStatus.ACTIVE,
                target_systems=system,
            )
        )
        if not open_campaigns:
            return

        hris_sys = System.objects.filter(
            organization_id=system.organization_id,
            is_system_of_truth=True,
            status=System.SystemStatus.ACTIVE,
        ).first()
        hris_data = (
            list(
                SystemUser.objects.filter(system=hris_sys).values(
                    "name", "email", "status", "department", "title", "role", "raw_data"
                )
            )
            if hris_sys
            else []
        )
        extracted = extract_enriched_system_users(system.id)
        if not extracted:
            return

        ai_svc = AiReviewService()
        for campaign in open_campaigns:
            scoped = (
                [u for u in extracted if u.get("is_privileged")]
                if campaign.review_scope == Campaign.ReviewScope.PRIVILEGED_ONLY
                else extracted
            )
            if scoped:
                ai_svc.conduct_access_review(campaign.id, system.id, scoped, hris_data)
                assign_campaign_reviewers(campaign, hris_data, actor)
                ReviewService.refresh_campaign_metrics(campaign)
