"""Lowercase connector registry mapping used by SyncService."""

from .amplitude import AmplitudeConnector
from .atlassian import AtlassianConnector
from .aws import AWSConnector
from .azure_ad import AzureADConnector
from .chilipiper import ChiliPiperConnector
from .claude import ClaudeConnector
from .cloudflare import CloudflareConnector
from .declarative_rest import DeclarativeRESTConnector
from .disconnected import DisconnectedConnector
from .gcp import GCPConnector
from .github import GitHubConnector
from .gitlab import GitLabConnector
from .gong import GongConnector
from .google_workspace import GoogleWorkspaceConnector
from .heymarket import HeymarketConnector
from .hris_csv import HRISCSVConnector
from .s3_csv import S3CSVConnector
from .salesforce import SalesforceConnector
from .scim import SCIMConnector
from .slack import SlackConnector
from .zoom import ZoomConnector

CONNECTOR_REGISTRY = {
    "aws": AWSConnector,
    "gcp": GCPConnector,
    "google_workspace": GoogleWorkspaceConnector,
    "salesforce": SalesforceConnector,
    "slack": SlackConnector,
    "zoom": ZoomConnector,
    "atlassian": AtlassianConnector,
    "amplitude": AmplitudeConnector,
    "gong": GongConnector,
    "azure_ad": AzureADConnector,
    "s3_csv": S3CSVConnector,
    "disconnected": DisconnectedConnector,
    "github": GitHubConnector,
    "gitlab": GitLabConnector,
    "cloudflare": CloudflareConnector,
    "heymarket": HeymarketConnector,
    "chilipiper": ChiliPiperConnector,
    "claude": ClaudeConnector,
    "hris_csv": HRISCSVConnector,
    "custom_rest": DeclarativeRESTConnector,
    "scim": SCIMConnector,
}
