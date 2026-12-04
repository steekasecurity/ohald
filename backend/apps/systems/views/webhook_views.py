import hmac
import hashlib
import json
import logging
import time
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from apps.core.context import clear_current_organization_id, set_current_organization_id
from ..services.sync_service import SystemSyncService
from ..models import SystemSyncRequest

logger = logging.getLogger(__name__)

class SlackWebhookView(APIView):
    """
    Webhook handler for Slack events.
    """
    authentication_classes = [] 
    permission_classes = []

    def post(self, request, *args, **kwargs):
        # 1. Verify Request
        if not self._verify_slack_request(request):
            return Response({"error": "Invalid signature"}, status=status.HTTP_403_FORBIDDEN)

        # 2. Handle URL Verification
        data = request.data
        if data.get('type') == 'url_verification':
            return Response({'challenge': data.get('challenge')})

        # 3. Handle Event Callback
        if data.get('type') == 'event_callback':
            event = data.get('event', {})
            event_type = event.get('type')

            # Handle messages with files or code blocks
            if event_type == 'message':
                self._handle_message_submission(event)
            
            return Response(status=status.HTTP_200_OK)

        return Response(status=status.HTTP_200_OK)

    def _verify_slack_request(self, request):
        slack_signing_secret = getattr(settings, 'SLACK_SIGNING_SECRET', None)
        if not slack_signing_secret:
            logger.warning("SLACK_SIGNING_SECRET not configured in settings.")
            return False

        timestamp = request.headers.get('X-Slack-Request-Timestamp')
        signature = request.headers.get('X-Slack-Signature')

        if not timestamp or not signature:
            logger.warning(f"Slack request missing required security headers. Timestamp: {timestamp}")
            return False

        try:
            if abs(time.time() - int(timestamp)) > 300:
                logger.warning("Rejected stale Slack request outside 300s replay window.")
                return False

            raw_body = request.body
            basestring = f"v0:{timestamp}:".encode('utf-8') + raw_body
            
            my_signature = 'v0=' + hmac.new(
                slack_signing_secret.encode('utf-8'),
                basestring,
                hashlib.sha256
            ).hexdigest()

            if not hmac.compare_digest(my_signature, signature):
                logger.error("CRITICAL: Slack signature mismatch detected!")
                return False
            
            return True
        except Exception:
            logger.error("Internal error during Slack signature verification.")
            return False

    def _handle_message_submission(self, event):
        if event.get('bot_id') or event.get('subtype'):
            return
        thread_ts = event.get('thread_ts')
        if not thread_ts:
            if event.get('channel_type') == 'im' and event.get('user') and event.get('text'):
                from ..services.slack_bot_service import SlackBotService

                SlackBotService().handle_access_request(event['user'], event['text'])
            return

        try:
            sync_request = SystemSyncRequest.all_objects.get(
                thread_ts=thread_ts,
                status=SystemSyncRequest.Status.PENDING,
            )
            set_current_organization_id(sync_request.organization_id)
            try:
                files = event.get('files', [])
                text_content = event.get('text', '')
                service = SystemSyncService()
                service.process_slack_submission(files, text_content, thread_ts)
            finally:
                clear_current_organization_id()
        except SystemSyncRequest.DoesNotExist:
            pass
        except Exception as e:
            logger.error(f"Error handling Slack message submission: {e}")

class TeamsWebhookView(APIView):
    """
    Webhook handler for Microsoft Teams events (Phase 9.3 Hardened).
    """
    authentication_classes = []
    permission_classes = []

    def post(self, request, *args, **kwargs):
        # 1. Verify Request (Spoofing Mitigation)
        if not self._verify_teams_request(request):
            return Response({"error": "Invalid signature"}, status=status.HTTP_403_FORBIDDEN)

        # 2. Handle incoming data (Simplified for demo)
        data = request.data
        # Teams sends different payload structures, but we'll extract text/files
        text_content = data.get('text', '')
        # In production, we'd handle MS Graph change notifications or bot messages
        
        logger.info(f"Teams evidence received (Verified).")
        return Response(status=status.HTTP_200_OK)

    def _verify_teams_request(self, request):
        """
        Verifies the HMAC signature from MS Teams.
        """
        teams_signing_secret = getattr(settings, 'TEAMS_SIGNING_SECRET', None)
        if not teams_signing_secret:
            return False

        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('HMAC '):
            return False

        signature = auth_header.replace('HMAC ', '')

        try:
            raw_body = request._request.body
            hashed = hmac.new(
                teams_signing_secret.encode('utf-8'),
                raw_body,
                hashlib.sha256
            )
            import base64
            my_signature = base64.b64encode(hashed.digest()).decode()

            return hmac.compare_digest(my_signature, signature)
        except Exception:
            return False
