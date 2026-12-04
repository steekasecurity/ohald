# Local Slack Integration & AI Vision Demo Guide

This guide explains how to demo the "Disconnected System" workflow locally, including the Slack request loop and AI Vision extraction.

## 1. Expose Your Local Server (ngrok)
Slack needs a public HTTPS URL to send webhooks to your local machine.

1. Install ngrok: `brew install ngrok/ngrok/ngrok` (on macOS).
2. Start the tunnel: `ngrok http 8000`
3. **Copy the Forwarding URL** (e.g., `https://a1b2-c3d4.ngrok-free.app`).

## 2. Configure the Slack App
1. Go to [api.slack.com/apps](https://api.slack.com/apps) and create a new app "From Scratch".
2. **Scopes:** Navigate to **OAuth & Permissions** and add the following **Bot Token Scopes**:
   - `chat:write` (To send requests and reminders)
   - `files:read` (To download screenshots/CSVs)
   - `files:write` (To upload final evidence reports)
   - `channels:history` (To read messages in public channels)
   - `groups:history` (To read messages in private channels)
3. **Events:** Navigate to **Event Subscriptions**:
   - Toggle "Enable Events".
   - **Request URL:** Paste your ngrok URL + `/api/webhooks/slack/` (e.g., `https://.../api/webhooks/slack/`).
   - Subscribe to Bot Events: `message.channels` and `message.groups`.
4. **Install:** Install the app to your workspace and copy the **Bot User OAuth Token**.

## 3. Update Environment Variables
Update your `backend/.env`:
```env
SLACK_BOT_TOKEN='xoxb-your-token'
SLACK_SIGNING_SECRET='your-signing-secret'
# Ensure Gemini Vision is configured via ADC
# Run `gcloud auth application-default login`
VERTEX_PROJECT_ID='your-gcp-project-id'
```

## 4. Slackbot Capabilities (Interactive Orchestration)
The platform includes a Slackbot that allows you to trigger reviews directly from your workspace.

### Step A: Configure Slash Command
1. Go to **Slash Commands** in your Slack App config.
2. Click **Create New Command**.
3. **Command:** `/access-review`
4. **Request URL:** Paste your ngrok URL + `/api/webhooks/slack/interactions/`
5. **Short Description:** Start an AI-powered access review.
6. Click **Save**.

### Step B: Configure Interactivity
1. Go to **Interactivity & Shortcuts** in your Slack App config.
2. Toggle **Interactivity** to ON.
3. **Request URL:** Use the same interactions URL as above (`.../api/webhooks/slack/interactions/`).
4. Click **Save Changes**.

### Step C: Trigger a Review via Bot
1. In any Slack channel where the bot is present, type: `/access-review`
2. A **modal** will appear.
3. Enter a **Campaign Name** and select the **Systems** you wish to audit.
4. Click **Start**.
5. The bot will DM you (or reply in channel) to confirm the review has started.

---

## 5. Running the Disconnected Demo Workflow
Use the CLI to create a system that requires Slack evidence:
```bash
ohlad create-system \
  --name "Legacy Finance App" \
  --type SAAS \
  --connector DISCONNECTED \
  --config '{"system_owner_slack_id": "C12345678"}' # Use a Channel ID or DM ID
```

### Step B: Trigger the Request
```bash
ohlad request-slack-sync <SYSTEM_ID>
```
*Wait for the bot to message the Slack channel.*

### Step C: Upload Evidence (The "Vision" Moment)
1. Reply to the bot's message in Slack.
2. **Upload a screenshot** of a user list or a simple CSV.
3. The platform will automatically:
   - Capture the file via the ngrok webhook.
   - Send the image to **Gemini Pro Vision**.
   - Extract the identities and populate the database.

### Step D: Verify Results
Run the report to see the extracted identities attributed to the "Legacy Finance App":
```bash
python scripts/generate_security_report.py --format text
```
*(Wait for AI generation via Gemini 3.5)*

## 5. Troubleshooting
- **Webhook Failures:** Check the `ngrok` dashboard (`http://localhost:4040`) to see the payloads Slack is sending.
- **Vision Extraction:** Ensure you have run `gcloud auth application-default login` and that the Vertex AI API is enabled in your Google Cloud project.
