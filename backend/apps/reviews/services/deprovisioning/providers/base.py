import abc
from typing import Dict, Any, Optional

class BaseDeprovisioningProvider(abc.ABC):
    """
    Polymorphic interface for deprovisioning access in external systems (Clean Code: G23).
    """
    def __init__(self, system_config: Dict[str, Any], credentials: Dict[str, Any]):
        self.config = system_config
        self.credentials = credentials

    @abc.abstractmethod
    def revoke_access(self, user_id: str, resource_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes the technical revocation of access for a user.
        Returns a result dictionary with status and metadata.
        """
        pass
