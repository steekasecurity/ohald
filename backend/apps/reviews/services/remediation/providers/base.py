import abc
from typing import Dict, Any, List

class BaseTicketingProvider(abc.ABC):
    """
    Polymorphic interface for deprovisioning ticket providers (G23).
    """
    def __init__(self, system_config: Dict[str, Any]):
        self.config = system_config

    @abc.abstractmethod
    def create_ticket(self, summary: str, description: str, priority: str = "High") -> str:
        """
        Creates a ticket in the external system and returns the ticket ID/Key.
        """
        pass

    @abc.abstractmethod
    def get_ticket_status(self, ticket_id: str) -> str:
        """
        Retrieves the current status of a ticket.
        """
        pass

    def add_comment(self, ticket_id: str, comment: str) -> bool:
        """Post an optional verification/audit comment back to the external ticket."""
        return False
