from abc import ABC, abstractmethod
from typing import List, Dict, Any

class BaseLLMReviewer(ABC):
    """
    Abstract base class for LLM-based access review providers.
    """
    @abstractmethod
    def generate_recommendations(self, system_name: str, target_users: List[Dict], hris_users: List[Dict]) -> List[Dict[str, Any]]:
        """
        Analyzes user access and returns a list of recommendations.
        
        Args:
            system_name: Name of the system being reviewed.
            target_users: List of user dicts from the target system.
            hris_users: List of user dicts from the HRIS (source of truth).

        Returns:
            List of dicts with keys: user_id, access_level, ai_action, ai_citation
        """
        pass
