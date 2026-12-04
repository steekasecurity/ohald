"""Slack status, history, and SOC2 evidence reporting helpers."""

import io
import logging
from typing import Any, Dict

from django.db import models

from apps.reviews.models import Campaign, Recommendation
from apps.systems.models import SystemSyncRequest

logger = logging.getLogger(__name__)


class SlackReportingMixin:
    """Mixin providing Slack slash-command status/history and campaign completion reports."""

    def send_access_status(self, channel_id: str) -> None:
        """Report current review blockers (delinquent managers & pending syncs) to Slack."""
        try:
            campaign = Campaign.objects.latest("id")
            recs = Recommendation.objects.filter(
                campaign=campaign, status="PENDING"
            ).select_related("reviewer")
            pending_syncs = SystemSyncRequest.objects.filter(status="PENDING")

            blocks: list[Dict[str, Any]] = [
                {
                    "type": "header",
                    "text": {"type": "plain_text", "text": "Current Access Review Blockers"},
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": (
                            f"*Campaign:* {campaign.name}\n"
                            f"*Pending Sign-offs:* {recs.count()}\n"
                            f"*Pending Data Requests:* {pending_syncs.count()}"
                        ),
                    },
                },
                {"type": "divider"},
            ]

            if recs.exists():
                delinquents = recs.values("reviewer__name").annotate(count=models.Count("id"))
                text = "*Delinquent Managers:*\n"
                for item in delinquents:
                    reviewer_name = item["reviewer__name"] or "Unassigned"
                    text += f"• {reviewer_name}: {item['count']} pending\n"
                blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})

            if pending_syncs.exists():
                text = "*Pending System Collections:*\n"
                for sync_req in pending_syncs:
                    text += (
                        f"• {sync_req.system.name} "
                        f"(Requested: {sync_req.created_at.strftime('%m/%d')})\n"
                    )
                blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})

            self.slack.send_message(
                channel=channel_id, text="Access Review Status", blocks=blocks
            )
        except Campaign.DoesNotExist:
            self.slack.send_message(
                channel=channel_id, text="No active access review campaign found."
            )
        except Exception as exc:
            logger.error("Error in send_access_status: %s", exc)
            error_text = f"Error fetching status: {exc}"
            if "channel_not_found" in str(exc):
                error_text = (
                    "ERROR: I need to be invited to this channel to provide status updates. "
                    "Please run `/invite @Ohlad Bot`."
                )
            try:
                self.slack.send_message(channel=channel_id, text=error_text)
            except Exception:
                logger.debug("Suppressed secondary Slack send error.")

    def send_access_history(self, channel_id: str) -> None:
        """List recent historical access review campaigns in Slack."""
        campaigns = Campaign.objects.order_by("-created_at")[:5]
        blocks: list[Dict[str, Any]] = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "Recent Access Review History"},
            }
        ]
        for camp in campaigns:
            blocks.append(
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": (
                            f"*ID:* `{camp.id}` | *{camp.name}*\n"
                            f"Status: {camp.status} | Date: {camp.created_at.strftime('%Y-%m-%d')}"
                        ),
                    },
                    "accessory": {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "View Details"},
                        "value": str(camp.id),
                        "action_id": "view_campaign_details",
                    },
                }
            )
        self.slack.send_message(channel=channel_id, text="Access Review History", blocks=blocks)

    def report_campaign_completion(self, campaign_id: int, channel_id: str) -> None:
        """Generate and upload the final CSV evidence pack and summary report to Slack."""
        from apps.reviews.services.report_service import ReportService

        report_service = ReportService()
        data = report_service.get_campaign_report_data(campaign_id)
        csv_content = report_service.generate_csv_report(campaign_id)

        campaign = data["campaign"]
        blocks: list[Dict[str, Any]] = [
            {"type": "header", "text": {"type": "plain_text", "text": "✅ Review Period Concluded"}},
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"*Campaign:* `{campaign['name']}`\n"
                        f"*Status:* {campaign['status']}\n"
                        f"*Prepared By:* Ohlad Governance Bot"
                    ),
                },
            },
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": "*[ 1. EXECUTION SUMMARY ]*"}},
        ]

        system_text = ""
        for stats in data["system_stats"]:
            emoji = "✅" if stats["status"] == "VERIFIED" else "⚠️"
            system_text += (
                f"• {stats['name']}: {stats['count']} identities ({emoji} {stats['status']})\n"
            )
        blocks.append(
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": system_text or "No systems were reviewed."},
            }
        )

        if data["persistent_risks"]:
            blocks.extend(
                [
                    {"type": "divider"},
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": (
                                "⚠️ *[ 2. TRENDING & PERSISTENCE ]*\n"
                                f"Detected {len(data['persistent_risks'])} un-remediated risks "
                                "from previous cycles."
                            ),
                        },
                    },
                ]
            )

        if data["system_revocations"]:
            blocks.extend(
                [
                    {"type": "divider"},
                    {
                        "type": "section",
                        "text": {"type": "mrkdwn", "text": "*🚩 [ 3. HIGH-RISK SYSTEM REVOCATIONS ]*"},
                    },
                ]
            )
            for sys_name, users in data["system_revocations"].items():
                user_list = "\n".join([f"• `{u['identity']}` ({u['email']})" for u in users])
                blocks.append(
                    {
                        "type": "section",
                        "text": {"type": "mrkdwn", "text": f"*System: {sys_name}*\n{user_list}"},
                    }
                )

        revocation_total = sum(len(u) for u in data["system_revocations"].values())
        blocks.extend(
            [
                {"type": "divider"},
                {
                    "type": "section",
                    "fields": [
                        {"type": "mrkdwn", "text": f"*Total Identities:*\n{data['total_identities']}"},
                        {"type": "mrkdwn", "text": f"*Mandatory Revocations:*\n{revocation_total}"},
                    ],
                },
                {
                    "type": "context",
                    "elements": [
                        {"type": "mrkdwn", "text": "The full audit-ready evidence pack is attached."}
                    ],
                },
            ]
        )

        self.slack.send_message(
            channel=channel_id,
            text=f"Review Period Concluded: {campaign['name']}",
            blocks=blocks,
        )
        self.slack.upload_file(
            channels=channel_id,
            file=io.BytesIO(csv_content.encode()),
            title=f"Access_Review_Evidence_Campaign_{campaign_id}.csv",
        )
