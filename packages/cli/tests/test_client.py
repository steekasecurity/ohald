import pytest
from unittest.mock import MagicMock, patch
import requests
from ohlad.client import OhladClient


@pytest.fixture
def client():
    with patch("ohlad.client.keyring.get_password") as mock_get:
        mock_get.return_value = "old_access_token"
        with patch("ohlad.client.keyring.set_password"):
            return OhladClient(api_url="http://api.test")


def _make_response(status_code: int, json_data):
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.json.return_value = json_data
    if status_code >= 400:
        err = requests.HTTPError(f"{status_code} Client Error")
        err.response = resp
        resp.raise_for_status.side_effect = err
    else:
        resp.raise_for_status.return_value = None
    return resp


def test_automatic_token_refresh(client):
    r1 = _make_response(401, {"detail": "Authentication credentials were not provided."})
    r_refresh = _make_response(200, {"access": "new_access_token"})
    r2 = _make_response(200, [{"id": 1, "name": "System 1"}])

    with patch.object(client.session, "request", side_effect=[r1, r2]) as mock_req, \
         patch("ohlad.client.requests.post", return_value=r_refresh) as mock_refresh, \
         patch("ohlad.client.keyring.get_password") as mock_get, \
         patch("ohlad.client.keyring.set_password"):
        mock_get.side_effect = (
            lambda service, user: "refresh_token" if user == "refresh_token" else "old_access_token"
        )
        systems = client.get_systems()

        assert len(systems) == 1
        assert systems[0]["name"] == "System 1"
        assert client.token == "new_access_token"
        assert client.session.headers["Authorization"] == "Bearer new_access_token"
        assert mock_req.call_count == 2
        assert mock_refresh.call_count == 1


def test_token_refresh_failure(client):
    r1 = _make_response(401, {"detail": "Authentication credentials were not provided."})
    r_refresh = _make_response(401, {"detail": "Token is invalid or expired"})

    with patch.object(client.session, "request", return_value=r1) as mock_req, \
         patch("ohlad.client.requests.post", return_value=r_refresh) as mock_refresh, \
         patch("ohlad.client.keyring.get_password") as mock_get:
        mock_get.side_effect = (
            lambda service, user: "refresh_token" if user == "refresh_token" else "old_access_token"
        )
        with pytest.raises(Exception) as excinfo:
            client.get_systems()

        assert "401" in str(excinfo.value)
        assert mock_req.call_count == 1
        assert mock_refresh.call_count == 1


def test_logout(client):
    with patch("ohlad.client.keyring.delete_password") as mock_delete:
        client.logout()

        assert mock_delete.call_count == 2
        assert client.token is None
        assert client.refresh_token is None
        assert "Authorization" not in client.session.headers
