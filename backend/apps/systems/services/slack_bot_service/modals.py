"""Slack modal workflows for Access Review campaigns and manager batch sign-off."""

import json
from typing import Any, Dict, Optional

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.reviews.models import Recommendation
from apps.systems.models import System
from apps.users.models import User


class SlackModalMixin:
    """Mixin providing Slack Block Kit modal interactions for access review campaigns."""

    def open_start_review_modal(
        self, trigger_id: str, slack_user_id: Optional[str] = None
    ) -> None:
        """Open a Slack modal allowing an active analyst/admin to select tenant systems."""
        if slack_user_id:
            actor = User.objects.filter(slack_id=slack_user_id, is_active=True).first()
            if not actor:
                return
            systems = System.all_objects.filter(
                organization_id=actor.organization_id, status=System.SystemStatus.ACTIVE
            )
        else:
            systems = System.objects.filter(status=System.SystemStatus.ACTIVE)
        options = [
            {
                "text": {"type": "plain_text", "text": f"{sys.name} ({sys.connector_type})"},
                "value": str(sys.id),
            }
            for sys in systems
        ]
        if not options:
            options.append(
                {
                    "text": {"type": "plain_text", "text": "No active systems found"},
                    "value": "none",
                }
            )

        view = {
            "type": "modal",
            "callback_id": "start_review_modal",
            "title": {"type": "plain_text", "text": "Start Access Review"},
            "submit": {"type": "plain_text", "text": "Start"},
            "close": {"type": "plain_text", "text": "Cancel"},
            "blocks": [
                {
                    "type": "input",
                    "block_id": "campaign_name_block",
                    "element": {
                        "type": "plain_text_input",
                        "action_id": "campaign_name_input",
                        "placeholder": {"type": "plain_text", "text": "e.g. Q2 2026 Audit"},
                    },
                    "label": {"type": "plain_text", "text": "Campaign Name"},
                },
                {
                    "type": "input",
                    "block_id": "systems_selection_block",
                    "element": {
                        "type": "checkboxes",
                        "action_id": "systems_selection_input",
                        "options": options,
                    },
                    "label": {"type": "plain_text", "text": "Select Systems to Review"},
                },
            ],
        }
        self.slack.open_modal(trigger_id, view)

    def handle_modal_submission(self, payload: Dict[str, Any]) -> None:
        """Handle creation of a new review campaign from the Slack modal."""
        values = payload["view"]["state"]["values"]
        name = values["campaign_name_block"]["campaign_name_input"]["value"]
        selected_options = values["systems_selection_block"]["systems_selection_input"][
            "selected_options"
        ]
        system_ids = [int(opt["value"]) for opt in selected_options if opt["value"] != "none"]

        slack_id = payload["user"]["id"]
        user = User.objects.filter(
            slack_id=slack_id,
            is_active=True,
            role__in=("GLOBAL_ADMIN", "COMPANY_ADMIN", "ANALYST"),
        ).first()
        if not user:
            return

        set_current_organization_id(user.organization_id)
        try:
            campaign = self.review_service.start_review(
                name=name, system_ids=system_ids, requester=user
            )
        finally:
            clear_current_organization_id()
        self.slack.send_message(
            channel=slack_id,
            text=(
                f"🚀 *Campaign '{name}' Initialized*\n"
                f"{len(system_ids)} systems are now under review. Managers have been notified."
            ),
            blocks=[
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": (
                            f"🚀 *Campaign '{name}' Initialized*\n"
                            f"{len(system_ids)} systems are now under review."
                        ),
                    },
                },
                {
                    "type": "actions",
                    "elements": [
                        {
                            "type": "button",
                            "text": {"type": "plain_text", "text": "Batch Review My Findings"},
                            "value": str(campaign.id),
                            "action_id": "open_batch_review",
                            "style": "primary",
                        }
                    ],
                },
            ],
        )

    def open_batch_review_modal(
        self, trigger_id: str, campaign_id: str, slack_user_id: str
    ) -> None:
        """Open the Manager Batch Review modal in Slack."""
        user = User.objects.filter(slack_id=slack_user_id, is_active=True).first()
        if not user:
            return

        recs = Recommendation.all_objects.filter(
            campaign_id=campaign_id, reviewer=user, status="PENDING"
        )
        verified_count = recs.filter(ai_action="APPROVE").count()
        exception_count = recs.exclude(ai_action="APPROVE").count()

        blocks: list[Dict[str, Any]] = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"Hello *{user.name}*, you have pending findings for this campaign.",
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Verified Matches:*\n{verified_count}"},
                    {"type": "mrkdwn", "text": f"*High-Risk Exceptions:*\n{exception_count}"},
                ],
            },
        ]

        if verified_count > 0:
            blocks.append(
                {
                    "type": "input",
                    "block_id": "batch_approve_block",
                    "element": {
                        "type": "checkboxes",
                        "action_id": "batch_approve_input",
                        "options": [
                            {
                                "text": {
                                    "type": "mrkdwn",
                                    "text": f"✅ *Approve All Verified ({verified_count})*",
                                },
                                "description": {
                                    "type": "plain_text",
                                    "text": "Confirm users matching HRIS baseline retain access.",
                                },
                                "value": "all_verified",
                            }
                        ],
                    },
                    "label": {"type": "plain_text", "text": "Batch Actions"},
                }
            )

        if exception_count > 0:
            blocks.extend(
                [
                    {"type": "divider"},
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": (
                                "⚠️ *Attention Required:* Exceptions must be reviewed manually "
                                "in the portal due to high drift or termination status."
                            ),
                        },
                    },
                ]
            )

        view = {
            "type": "modal",
            "callback_id": "batch_review_modal",
            "private_metadata": json.dumps({"campaign_id": campaign_id}),
            "title": {"type": "plain_text", "text": "Manager Batch Review"},
            "submit": {"type": "plain_text", "text": "Apply Actions"},
            "close": {"type": "plain_text", "text": "Close"},
            "blocks": blocks,
        }
        self.slack.open_modal(trigger_id, view)

    def handle_batch_review_submission(self, payload: Dict[str, Any]) -> None:
        """Commit batch approval from the Slack Manager Batch Review modal."""
        metadata = json.loads(payload["view"]["private_metadata"])
        campaign_id = metadata["campaign_id"]
        values = payload["view"]["state"]["values"]
        batch_block = values.get("batch_approve_block", {}).get("batch_approve_input", {})
        selected = [opt["value"] for opt in batch_block.get("selected_options", [])]

        if "all_verified" not in selected:
            return

        slack_id = payload["user"]["id"]
        user = User.objects.filter(slack_id=slack_id, is_active=True).first()
        if not user:
            return

        set_current_organization_id(user.organization_id)
        try:
            result = self.review_service.batch_approve_verified(int(campaign_id), user)
        finally:
            clear_current_organization_id()
        self.slack.send_message(
            channel=slack_id,
            text=(
                f"✅ *Batch Approval Successful*\n"
                f"Approved {result['approved_count']} verified identities.\n"
                f"Remaining exceptions: {result['remaining_exceptions']}"
            ),
        )
