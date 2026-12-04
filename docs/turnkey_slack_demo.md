# Turnkey Slack Demo: Automated Collection Workflow

This guide provides a "Plug-and-Play" configuration for your Slack Organization to demonstrate the bot automatically messaging stakeholders for evidence.

## 1. Instant App Setup (Manifest)
The fastest way to set up your Slack App is using the **App Manifest**.

1. Go to [api.slack.com/apps](https://api.slack.com/apps).
2. Click **Create New App** -> **From an app manifest**.
3. Select your workspace.
4. Paste the following JSON (replace `YOUR_NGROK_URL` with your actual ngrok base URL):

```json
{
    "display_information": {
        "name": "Ohlad Governance Bot",
        "description": "AI-Powered Access Review Assistant",
        "background_color": "#1a1b1e"
    },
    "features": {
        "app_home": {
            "messages_tab_enabled": true,
            "messages_tab_read_only_enabled": false
        },
        "bot_user": {
            "display_name": "Ohlad Bot",
            "always_online": true
        },
        "slash_commands": [
            {
                "command": "/access-review",
                "url": "YOUR_NGROK_URL/api/webhooks/slack/interactions/",
                "description": "Start an AI-powered access review",
                "usage_hint": "[Campaign Name]"
            },
            {
                "command": "/access-status",
                "url": "YOUR_NGROK_URL/api/webhooks/slack/interactions/",
                "description": "View current review blockers and non-responders"
            }
        ]
    },
    "oauth_config": {
        "scopes": {
            "bot": [
                "channels:history",
                "chat:write",
                "files:read",
                "files:write",
                "groups:history",
                "im:history",
                "mpim:history",
                "commands",
                "users:read",
                "users:read.email",
                "team:read"
            ]
        }
    },
    "settings": {
        "event_subscriptions": {
            "request_url": "YOUR_NGROK_URL/api/webhooks/slack/",
            "bot_events": [
                "message.channels",
                "message.groups"
            ]
        },
        "interactivity": {
            "is_enabled": true,
            "request_url": "YOUR_NGROK_URL/api/webhooks/slack/interactions/"
        },
        "org_deploy_enabled": false,
        "socket_mode_enabled": false,
        "token_rotation_enabled": false
    }
}
```

## 2. The Demo Script: "Automatic Data Collection"

### Setup
1. Invite the Bot to a channel: `/invite @Ohlad Bot`.
2. Get the **Channel ID** (right-click channel -> View Channel Details -> ID at bottom).
3. Create a disconnected system in the CLI:
   ```bash
   ohlad create-system --name "Legacy Finance" --connector DISCONNECTED --config '{"system_owner_slack_id": "YOUR_CHANNEL_ID"}'
   ```

### Scene 1: The Request (Bot Action)
As the Security Analyst, trigger the automated collection:
```bash
ohlad request-slack-sync 1
```
**Action:** The bot will immediately post a professional request to the Slack channel, asking for a user list.

### Scene 2: The Submission (Owner Action)
As the System Owner:
1. Reply to that thread.
2. **Upload a screenshot** of a simple table or a CSV.
**Moment:** The bot will instantly reply with a "Processing" confirmation.

### Scene 3: The Intelligence (Vision Result)
As the Analyst, show that the "Offline" data is now "Live":
```bash
# Verify the users were extracted from the image
ohlad list-systems
python scripts/generate_security_report.py --format text
```
**The result:** You will see the users from the screenshot now categorized as part of the "Legacy Finance" system.

---

## 3. Demo Key Points for Stakeholders
- **Zero Friction:** Owners don't need to learn a new tool; they just use Slack.
- **AI Vision:** We turn unstructured noise (screenshots) into structured audit data.
- **Evidence Loop:** The platform captures the raw image, the extraction timestamp, and the AI reasoning in one immutable record.
