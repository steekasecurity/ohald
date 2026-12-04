import pytest
from unittest.mock import MagicMock

from pytest_factoryboy import register
from tests.factories import (
    CampaignFactory,
    RecommendationFactory,
    SystemAccountFactory,
    SystemFactory,
    SystemUserFactory,
    UserFactory,
)

from apps.core.context import clear_current_organization_id

register(UserFactory)
register(SystemFactory)
register(CampaignFactory)
register(RecommendationFactory)
register(SystemUserFactory)
register(SystemAccountFactory)


@pytest.fixture(autouse=True)
def reset_tenant_context():
    """Ensure thread-local tenant context never leaks across tests."""
    clear_current_organization_id()
    yield
    clear_current_organization_id()


@pytest.fixture
def admin_user(db, django_user_model):
    """Create a superuser with a strong password satisfying AUTH_PASSWORD_VALIDATORS."""
    email = "admin@example.com"
    try:
        return django_user_model._default_manager.get(email=email)
    except django_user_model.DoesNotExist:
        return django_user_model._default_manager.create_superuser(
            email=email,
            password="StrongAdminPass!2026#X",
        )


@pytest.fixture(autouse=True)
def disable_external_network(mocker):
    """
    Safety fixture to ensure no test inadvertently makes a real network or cloud metadata call.
    """
    mocker.patch("requests.Session.request", side_effect=RuntimeError("Real network call blocked in tests"))
    try:
        mocker.patch(
            "slack_sdk.web.base_client.BaseClient._urllib_api_call",
            return_value={"ok": True, "ts": "1234567890.000100", "channel": "C_MOCK"},
        )
    except Exception:
        pass
    try:
        mocker.patch("httpx.Client.send", side_effect=RuntimeError("Real httpx network call blocked in tests"))
    except Exception:
        pass
    try:
        mock_creds = MagicMock()
        mock_creds.universe_domain = "googleapis.com"
        mocker.patch("google.auth.default", return_value=(mock_creds, "test-project-id"))
    except Exception:
        pass


@pytest.fixture
def mock_requests(mocker):
    """
    Centralized mock for the 'requests' library used by SaaS connectors.
    """
    return {
        "get": mocker.patch("requests.get"),
        "post": mocker.patch("requests.post"),
        "put": mocker.patch("requests.put"),
        "patch": mocker.patch("requests.patch"),
        "delete": mocker.patch("requests.delete"),
    }


@pytest.fixture
def mock_boto3(mocker):
    """
    Centralized mock for AWS SDK.
    """
    return {
        "client": mocker.patch("boto3.client"),
        "resource": mocker.patch("boto3.resource"),
    }


@pytest.fixture
def mock_google_api(mocker):
    """
    Centralized mock for Google Cloud and Workspace discovery APIs.
    """
    mock_creds = MagicMock()
    mock_creds.universe_domain = "googleapis.com"

    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_creds.request.return_value = (mock_resp, b"{}")

    mock_creds.with_subject.return_value = mock_creds
    mock_creds.create_scoped.return_value = mock_creds
    mock_creds.authorize.return_value = mock_creds
    mock_creds.credentials = mock_creds

    mock_creds_factory = mocker.patch("google.oauth2.service_account.Credentials.from_service_account_info")
    mock_creds_factory.return_value = mock_creds

    mock_build = MagicMock()
    mocker.patch("googleapiclient.discovery.build", mock_build)

    try:
        mocker.patch("apps.systems.services.connectors.google_workspace.build", mock_build)
    except (ImportError, AttributeError):
        pass

    try:
        mock_discovery = MagicMock()
        mock_discovery.build = mock_build
        mocker.patch("apps.systems.services.connectors.gcp.discovery", mock_discovery)
    except (ImportError, AttributeError):
        pass

    return {"build": mock_build, "creds": mock_creds_factory, "mock_creds": mock_creds}


@pytest.fixture
def mock_vertex_ai(mocker):
    """
    Centralized mock for Vertex AI / Gemini integration.
    """
    mock_generative_model = mocker.patch("google.cloud.aiplatform.GenerativeModel")
    return {"GenerativeModel": mock_generative_model}


@pytest.fixture
def mock_slack(mocker):
    """
    Centralized mock for Slack SDK.
    """
    mock_web_client = mocker.patch("slack_sdk.WebClient")
    return {"WebClient": mock_web_client}
