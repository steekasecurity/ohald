# Service Connection Guide: Vertex AI

This guide explains how to set up and verify the connection between the Ohlad backend and Google Cloud Vertex AI.

## 1. Prerequisites

- **Google Cloud Project**: You need an active GCP project with the Vertex AI API enabled.
- **gcloud CLI**: Installed and authenticated on your local machine. [Installation Guide](https://cloud.google.com/sdk/docs/install).
- **Python 3.10+**: The backend runs on Python.

## 2. Set up Application Default Credentials (ADC)

Ohlad uses Application Default Credentials to authenticate with Google Cloud services.

1.  **Login to gcloud**:
    ```bash
    gcloud auth login
    ```
2.  **Set your active project**:
    ```bash
    gcloud config set project YOUR_PROJECT_ID
    ```
3.  **Generate ADC**:
    ```bash
    gcloud auth application-default login
    ```
    This command will open a browser window for authentication and save a JSON key file to a well-known location on your machine (e.g., `~/.config/gcloud/application_default_credentials.json`).

## 3. Verify Connection

You can verify the connection using the provided test script.

### Using the Python Script

1. Ensure your virtual environment is active and dependencies are installed:
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. Run the verification script:
   ```bash
   python ../scripts/verify_vertex_connection.py --project YOUR_PROJECT_ID
   ```

### Using curl

If you have an access token, you can test the REST API directly:

```bash
ACCESS_TOKEN=$(gcloud auth application-default print-access-token)
PROJECT_ID="YOUR_PROJECT_ID"

curl -X POST 
-H "Authorization: Bearer $ACCESS_TOKEN" 
-H "Content-Type: application/json; charset=utf-8" 
-d '{
  "contents": [{
    "parts": [{"text": "Write a short poem about access reviews."}]
  }]
}' 
"https://aiplatform.googleapis.com/v1/projects/$PROJECT_ID/locations/global/publishers/google/models/gemini-2.5-flash-lite:generateContent"
```

## 4. Configure Backend .env

Update your `backend/.env` file with the following variables:

```env
# Vertex AI Configuration
VERTEX_PROJECT_ID=your-project-id
VERTEX_LOCATION=global
VERTEX_MODEL_NAME=gemini-2.5-flash-lite
```
