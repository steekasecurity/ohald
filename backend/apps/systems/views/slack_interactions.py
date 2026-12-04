"""Webhook handler for Slack Slash Commands and Block Kit Interactivity."""

import json
import logging

from rest_framework import status
from rest_framework.response import Response

from ..services.slack_bot_service import SlackBotService
from .webhook_views import SlackWebhookView

logger = logging.getLogger(__name__)


class SlackInteractionsView(SlackWebhookView):
    """Handle Slack slash commands, modal submissions, and interactive JIT approval buttons."""

    def post(self, request, *args, **kwargs):
        if not self._verify_slack_request(request):
            return Response({"error": "Invalid signature"}, status=status.HTTP_403_FORBIDDEN)

        bot_service = SlackBotService()
        payload_str = request.data.get("payload")
        if payload_str:
            payload = json.loads(payload_str)
            p_type = payload.get("type")

            if p_type == "view_submission":
                callback_id = payload.get("view", {}).get("callback_id")
                if callback_id == "start_review_modal":
                    bot_service.handle_modal_submission(payload)
                    return Response({"response_action": "clear"})
                if callback_id == "batch_review_modal":
                    bot_service.handle_batch_review_submission(payload)
                    return Response({"response_action": "clear"})

            elif p_type == "block_actions":
                actor_slack_id = payload.get("user", {}).get("id", "")
                for action in payload.get("actions", []):
                    action_id = action.get("action_id")
                    trigger_id = payload.get("trigger_id")

                    if action_id == "open_batch_review":
                        bot_service.open_batch_review_modal(
                            trigger_id, action.get("value"), actor_slack_id
                        )
                    elif action_id == "jit_approve":
                        try:
                            res = bot_service.approve_jit_grant(
                                int(action.get("value")), actor_slack_id
                            )
                            return Response(res, status=status.HTTP_200_OK)
                        except PermissionError as exc:
                            return Response(
                                {"error": str(exc)}, status=status.HTTP_403_FORBIDDEN
                            )
                    elif action_id == "jit_deny":
                        try:
                            res = bot_service.deny_jit_grant(
                                int(action.get("value")), actor_slack_id
                            )
                            return Response(res, status=status.HTTP_200_OK)
                        except PermissionError as exc:
                            return Response(
                                {"error": str(exc)}, status=status.HTTP_403_FORBIDDEN
                            )

            return Response(status=status.HTTP_200_OK)

        if "command" in request.data:
            command = request.data.get("command")
            trigger_id = request.data.get("trigger_id")

            if command == "/access-review":
                bot_service.open_start_review_modal(trigger_id, request.data.get("user_id"))
                return Response("")
            if command == "/access-status":
                bot_service.send_access_status(request.data.get("channel_id"))
                return Response("")
            if command == "/access-history":
                bot_service.send_access_history(request.data.get("channel_id"))
                return Response("")

        return Response(status=status.HTTP_200_OK)
