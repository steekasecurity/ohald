import json
import logging
from typing import Any, Dict, List, Union

logger = logging.getLogger(__name__)

# List of keys that MUST be redacted to remain STRIDE-compliant
SENSITIVE_KEYS = {
    'password', 'token', 'access_token', 'refresh_token', 'refresh', 'secret',
    'client_secret', 'access_key', 'private_key', 'credentials',
    'authorization', 'signature', 'signing_secret', 'key',
    'device_code', 'user_code', 'api_key', 'api_token', 'totp', 'otpauth',
}

def redact_sensitive_data(data: Any) -> Any:
    """
    Recursively redacts sensitive keys from dictionaries and lists (Clean Code: G30).
    """
    if isinstance(data, dict):
        new_dict = {}
        for key, value in data.items():
            if any(sk in key.lower() for sk in SENSITIVE_KEYS):
                new_dict[key] = "[REDACTED]"
            else:
                new_dict[key] = redact_sensitive_data(value)
        return new_dict
    elif isinstance(data, list):
        return [redact_sensitive_data(item) for item in data]
    return data

def scrub_body(body: bytes, content_type: str = "application/json") -> str:
    """
    Parses a raw body and redacts it if it's JSON.
    """
    if not body:
        return ""
    
    if "application/json" in content_type:
        try:
            data = json.loads(body.decode('utf-8'))
            scrubbed_data = redact_sensitive_data(data)
            return json.dumps(scrubbed_data)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return "[UNPARSABLE BINARY DATA]"
    
    return "[NON-JSON BODY REDACTED FOR SAFETY]"
