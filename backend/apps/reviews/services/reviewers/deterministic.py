import logging
from typing import List, Dict, Any, Optional
from .rules import (
    OrphanAccountRule,
    TerminatedUserRule,
    StaleIdentityRule,
    MachineRiskRule,
    ActiveUserRule,
    LeastPrivilegeRule,
    GlobalPolicyRule,
    PeerGroupRule
)

logger = logging.getLogger(__name__)

class DeterministicReviewer:
    """
    Conducts rule-based access reviews by comparing Target System data against HRIS data.
    """

    def __init__(self):
        self.rules = [
            TerminatedUserRule(),
            MachineRiskRule(),
            StaleIdentityRule(),
            LeastPrivilegeRule(),
            OrphanAccountRule(),
            ActiveUserRule()
        ]

    def generate_recommendations(self, system_name: str, target_users: List[Dict], hris_users: List[Dict]) -> List[Dict[str, Any]]:
        """
        Analyzes user access using deterministic rules.
        """
        recommendations = []
        
        # Inject dynamic system-specific rules
        dynamic_rules = [
            GlobalPolicyRule(system_name),
            PeerGroupRule(target_users, hris_users)
        ]
        all_rules = dynamic_rules + self.rules
        
        # Create a lookup for HRIS users by email
        hris_map = {}
        for u in hris_users:
            if u.get('email'):
                email_key = u.get('email').lower().strip()
                hris_map[email_key] = u

        for user in target_users:
            raw_email = user.get('email') or user.get('mail')
            if not raw_email:
                continue
                
            email = raw_email.lower().strip()
            hris_user = hris_map.get(email)
            
            for rule in all_rules:
                recommendation = rule.evaluate(user, hris_user)
                if recommendation:
                    recommendations.append(recommendation)
                    break

        return recommendations
