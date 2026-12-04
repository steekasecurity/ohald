from abc import ABC, abstractmethod
from typing import Dict, Any, Optional

class BaseAuditRule(ABC):
    """
    Abstract base class for audit rules.
    """

    @abstractmethod
    def evaluate(self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Evaluates the rule against a user and their HRIS data.
        
        Args:
            user: The user data from the target system.
            hris_user: The user data from the HRIS system (if available).
            
        Returns:
            A recommendation dictionary if the rule applies, otherwise None.
        """
        pass
