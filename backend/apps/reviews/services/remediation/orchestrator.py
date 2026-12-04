"""Remediation orchestrator routing manual/failed findings to tenant ITSM providers."""

import json
import logging
from typing import Any, Dict

from apps.reviews.models import Campaign, Recommendation
from apps.systems.models import System
from .providers.base import BaseTicketingProvider
from .providers.jira import JiraProvider
from .providers.servicenow import ServiceNowProvider

logger = logging.getLogger(__name__)

ITSM_PROVIDERS = {
    "JIRA": JiraProvider,
    "SERVICENOW": ServiceNowProvider,
}


def build_itsm_provider_config(system: System) -> Dict[str, Any]:
    """Merge non-secret System.config with decrypted System.credentials for ITSM calls."""
    merged: Dict[str, Any] = dict(system.config or {})
    if system.credentials:
        try:
            creds = json.loads(system.credentials)
            if isinstance(creds, dict):
                merged.update(creds)
        except json.JSONDecodeError:
            logger.error("Invalid JSON credentials on ticketing system %s", system.name)
    return merged


def resolve_tenant_itsm_provider(organization_id: Any) -> BaseTicketingProvider:
    """Resolve active tenant Jira/ServiceNow provider with decrypted credentials, or unconfigured Jira fallback."""
    systems = System.all_objects.filter(
        organization_id=organization_id, type="TICKETING"
    ).order_by("-status", "id")
    for system in systems:
        provider_cls = ITSM_PROVIDERS.get((system.connector_type or "").upper())
        if provider_cls:
            return provider_cls(build_itsm_provider_config(system))
    return JiraProvider({})


class RemediationOrchestrator:
    """Orchestrates remediation tickets and failure escalations across Jira and ServiceNow."""

    def __init__(self) -> None:
        self.providers = ITSM_PROVIDERS

    def remediate_campaign(self, campaign_id: int) -> None:
        """Process a completed campaign and generate ITSM tickets for mandates."""
        try:
            campaign = Campaign.all_objects.get(id=campaign_id)
            findings = Recommendation.all_objects.filter(
                campaign=campaign, ai_action__in=["REVOKE", "DOWNGRADE"]
            ).exclude(
                status__in=["APPROVED_MANUAL", "REJECTED", "DEPROVISIONED"]
            )
            if not findings.exists():
                return

            ticketing_systems = System.all_objects.filter(
                organization_id=campaign.organization_id, type="TICKETING"
            )
            if not ticketing_systems.exists():
                logger.warning(
                    "No ticketing systems configured for organization %s.",
                    campaign.organization_id,
                )
                return

            for system in ticketing_systems:
                provider_class = self.providers.get((system.connector_type or "").upper())
                if not provider_class:
                    continue
                provider = provider_class(build_itsm_provider_config(system))

                for finding in findings:
                    ticket_id = self._create_remediation_ticket(provider, finding)
                    if hasattr(finding, "remediation_ticket_id"):
                        finding.remediation_ticket_id = ticket_id
                        finding.save(update_fields=["remediation_ticket_id"])
        except Campaign.DoesNotExist:
            logger.error("Campaign %s not found.", campaign_id)
        except Exception as exc:
            logger.error("Remediation orchestration failed: %s", exc, exc_info=True)

    @staticmethod
    def _create_remediation_ticket(provider: BaseTicketingProvider, finding: Recommendation) -> str:
        """Create an ITSM ticket for a single unapproved/unresolved REVOKE or DOWNGRADE finding."""
        identity_label = (
            finding.user.name
            if getattr(finding, "user", None)
            else (
                getattr(finding, "user_email", None)
                or finding.user_id_external
                or "Orphan Account"
            )
        )
        summary = f"MANDATORY {finding.ai_action}: {identity_label} access"
        description = (
            f"Target System: {(finding.matching_evidence or {}).get('system_name', 'Unknown')}\n"
            f"Entitlement: {finding.access_level}\n"
            f"Rationale: {finding.ai_citation}\n"
            f"Evidence: Attached in Ohlad Platform"
        )
        return provider.create_ticket(summary, description)

    def escalate_failure(self, recommendation: Recommendation, error_details: str) -> None:
        """Escalate an automated deprovisioning failure by creating an urgent ITSM ticket."""
        ticketing_systems = System.all_objects.filter(
            organization_id=recommendation.organization_id, type="TICKETING"
        )
        identity_email = (
            recommendation.user.email
            if getattr(recommendation, "user", None)
            else (getattr(recommendation, "user_email", None) or recommendation.user_id_external or "unknown")
        )

        for system in ticketing_systems:
            provider_class = self.providers.get((system.connector_type or "").upper())
            if not provider_class:
                continue
            provider = provider_class(build_itsm_provider_config(system))
            summary = f"URGENT: Deprovisioning Failure for {identity_email}"
            description = (
                f"Automated access removal FAILED.\n"
                f"System: {(recommendation.matching_evidence or {}).get('system_name')}\n"
                f"Error: {error_details}\n"
                f"Please deprovision this user MANUALLY immediately to close the audit finding."
            )
            ticket_id = provider.create_ticket(summary, description, priority="Critical")
            if hasattr(recommendation, "remediation_ticket_id"):
                recommendation.remediation_ticket_id = ticket_id
                recommendation.save(update_fields=["remediation_ticket_id"])
