import pytest
import json
from apps.core.utils.redaction import redact_sensitive_data, scrub_body

class TestLoggingRedaction:
    """
    Tests for Phase 16.6: Secure Raw Logging (STRIDE Compatibility).
    """

    def test_redact_sensitive_keys_recursive(self):
        """
        Verify that sensitive keys are masked regardless of nesting.
        """
        data = {
            "username": "bob",
            "password": "secret-password",
            "metadata": {
                "access_token": "token-123",
                "nested": {
                    "client_secret": "shhh"
                }
            },
            "list": [
                {"key": "value"},
                {"secret": "more-shhh"}
            ]
        }
        
        redacted = redact_sensitive_data(data)
        
        # Plain keys
        assert redacted['username'] == "bob"
        assert redacted['password'] == "[REDACTED]"
        
        # Nested keys
        assert redacted['metadata']['access_token'] == "[REDACTED]"
        assert redacted['metadata']['nested']['client_secret'] == "[REDACTED]"
        
        # List keys
        assert redacted['list'][0]['key'] == "[REDACTED]" # 'key' is in SENSITIVE_KEYS
        assert redacted['list'][1]['secret'] == "[REDACTED]"

    def test_scrub_body_json_success(self):
        body = b'{"email": "test@test.com", "password": "mypassword"}'
        result = scrub_body(body, "application/json")
        
        data = json.loads(result)
        assert data['email'] == "test@test.com"
        assert data['password'] == "[REDACTED]"

    def test_scrub_body_non_json_safety(self):
        body = b'some random text'
        result = scrub_body(body, "text/plain")
        assert "REDACTED FOR SAFETY" in result
