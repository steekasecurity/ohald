"""Factory mapping System.ConnectorType values to concrete BaseConnector classes."""

from ..models import System
from .connectors.amplitude import AmplitudeConnector
from .connectors.atlassian import AtlassianConnector
from .connectors.aws import AWSConnector
from .connectors.azure_ad import AzureADConnector
from .connectors.base import BaseConnector
from .connectors.chilipiper import ChiliPiperConnector
from .connectors.claude import ClaudeConnector
from .connectors.cloudflare import CloudflareConnector
from .connectors.declarative_rest import DeclarativeRESTConnector
from .connectors.disconnected import DisconnectedConnector
from .connectors.gcp import GCPConnector
from .connectors.github import GitHubConnector
from .connectors.gitlab import GitLabConnector
from .connectors.gong import GongConnector
from .connectors.google_workspace import GoogleWorkspaceConnector
from .connectors.heymarket import HeymarketConnector
from .connectors.hris_csv import HRISCSVConnector
from .connectors.s3_csv import S3CSVConnector
from .connectors.salesforce import SalesforceConnector
from .connectors.scim import SCIMConnector
from .connectors.slack import SlackConnector
from .connectors.zoom import ZoomConnector


class ConnectorFactory:
    """Instantiate the appropriate connector implementation for a System."""

    _connector_map = {
        System.ConnectorType.DISCONNECTED: DisconnectedConnector,
        System.ConnectorType.AWS: AWSConnector,
        System.ConnectorType.GCP: GCPConnector,
        System.ConnectorType.GOOGLE_WORKSPACE: GoogleWorkspaceConnector,
        System.ConnectorType.AZURE_AD: AzureADConnector,
        System.ConnectorType.ATLASSIAN: AtlassianConnector,
        System.ConnectorType.ZOOM: ZoomConnector,
        System.ConnectorType.AMPLITUDE: AmplitudeConnector,
        System.ConnectorType.GONG: GongConnector,
        System.ConnectorType.SALESFORCE: SalesforceConnector,
        System.ConnectorType.SLACK: SlackConnector,
        System.ConnectorType.S3_CSV: S3CSVConnector,
        System.ConnectorType.GITHUB: GitHubConnector,
        System.ConnectorType.GITLAB: GitLabConnector,
        System.ConnectorType.CLOUDFLARE: CloudflareConnector,
        System.ConnectorType.HEYMARKET: HeymarketConnector,
        System.ConnectorType.CHILIPIPER: ChiliPiperConnector,
        System.ConnectorType.CLAUDE: ClaudeConnector,
        System.ConnectorType.HRIS_CSV: HRISCSVConnector,
        System.ConnectorType.CUSTOM_REST: DeclarativeRESTConnector,
        System.ConnectorType.SCIM: SCIMConnector,
    }

    @classmethod
    def get_connector(cls, system: System) -> BaseConnector:
        """Return an initialized BaseConnector subclass for `system`."""
        connector_class = cls._connector_map.get(system.connector_type)
        if not connector_class:
            raise NotImplementedError(
                f"Connector type '{system.connector_type}' is not supported yet."
            )
        return connector_class(system)
