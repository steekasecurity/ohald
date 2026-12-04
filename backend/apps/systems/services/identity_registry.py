from django.db import transaction
from apps.systems.models import System, SystemAccount, SystemUser, SystemGroup, SystemAccess
from typing import Optional, Dict, Any, List
from datetime import datetime

class IdentityRegistryService:
    """
    Centralized service for registering identities (accounts, users, access) from external systems.
    Ensures consistent multi-tenant isolation and data integrity.
    """

    @transaction.atomic
    def register_account(
        self,
        system: System,
        account_id: str,
        name: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> SystemAccount:
        """
        Registers or updates a system account.
        
        Args:
            system: The System this account belongs to.
            account_id: Unique identifier for the account in the external system.
            name: Display name for the account.
            metadata: Additional metadata for the account.
            
        Returns:
            The created or updated SystemAccount instance.
        """
        account, _ = SystemAccount.objects.update_or_create(
            system=system,
            account_id=account_id,
            defaults={
                'name': name,
                'metadata': metadata or {},
                'organization_id': system.organization_id
            }
        )
        return account

    @transaction.atomic
    def register_user(
        self,
        system: System,
        account: Optional[SystemAccount],
        user_id: str,
        name: str,
        email: str,
        user_type: str = SystemUser.UserType.HUMAN,
        status: Optional[str] = None,
        last_login: Optional[datetime] = None,
        raw_data: Optional[Dict[str, Any]] = None
    ) -> SystemUser:
        """
        Registers or updates a system user.
        """
        user, created = SystemUser.all_objects.update_or_create(
            system=system,
            user_id=user_id,
            defaults={
                'account': account,
                'name': name,
                'email': email,
                'user_type': user_type,
                'status': status,
                'last_login': last_login,
                'raw_data': raw_data or {},
                'organization_id': system.organization_id
            }
        )
        
        # Phase 3.1: Trigger Mover Detection on HRIS sync
        if system.is_system_of_truth:
            from apps.users.services.mover_detection_service import MoverDetectionService
            mover_service = MoverDetectionService()
            mover_service.handle_hris_update(email, raw_data or {})

        return user

    @transaction.atomic
    def register_access(
        self,
        user: SystemUser,
        account: Optional[SystemAccount],
        resource_type: str,
        resource_id: str,
        access_level: str,
        entitlements: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> SystemAccess:
        """
        Registers or updates a user's access to a resource.
        
        Args:
            user: The SystemUser who has access.
            account: Optional SystemAccount associated with this access.
            resource_type: Type of resource (e.g., 'group', 'role').
            resource_id: Unique identifier for the resource.
            access_level: Level of access (e.g., 'admin', 'member').
            entitlements: List of granular permissions.
            metadata: Additional context for the access.
            
        Returns:
            The created or updated SystemAccess instance.
        """
        access, created = SystemAccess.all_objects.update_or_create(
            user=user,
            resource_type=resource_type,
            resource_id=resource_id,
            defaults={
                'account': account,
                'access_level': access_level,
                'entitlements': entitlements or [],
                'metadata': metadata or {},
                'organization_id': user.organization_id
            }
        )
        
        # Phase 13.3: Continuous Drift Detection
        if created and not user.system.is_system_of_truth:
            self._analyze_drift(user, access)
            
        return access

    @transaction.atomic
    def register_group(
        self,
        system: System,
        group_id: str,
        name: str,
        account: Optional[SystemAccount] = None,
        member: Optional[SystemUser] = None,
    ) -> SystemGroup:
        """Registers or updates a SystemGroup and optionally links a member."""
        group, _ = SystemGroup.all_objects.update_or_create(
            system=system,
            group_id=group_id,
            defaults={
                'name': name,
                'account': account,
                'organization_id': system.organization_id,
            },
        )
        if member is not None:
            group.members.add(member)
        return group

    def _analyze_drift(self, user: SystemUser, access: SystemAccess):
        """
        Analyzes newly detected access to determine if it is out-of-band and high-risk.
        """
        is_high_priv = any(kw in access.access_level.lower() for kw in ['admin', 'owner', 'root', 'super', 'administrator'])
        
        if is_high_priv:
            # Check if there is an active or recently approved recommendation for this
            from apps.reviews.models import Recommendation
            from django.utils import timezone
            from datetime import timedelta
            
            recent_approval = Recommendation.objects.filter(
                user__email=user.email,
                campaign__target_systems=user.system,
                status__in=['APPROVED_AI', 'APPROVED_MANUAL'],
                reviewed_at__gte=timezone.now() - timedelta(days=30)
            ).exists()
            
            if not recent_approval:
                from apps.audit.models import DriftAlert
                import logging
                logger = logging.getLogger(__name__)
                
                alert_details = f"Out-of-band high privilege access detected: {access.access_level}. No corresponding Ohlad approval found in the last 30 days."
                logger.warning(f"DRIFT DETECTED: {user.email} on {user.system.name} - {alert_details}")
                
                DriftAlert.objects.create(
                    system=user.system,
                    user_email=user.email,
                    access_level=access.access_level,
                    risk_level=DriftAlert.RiskLevel.HIGH,
                    details=alert_details,
                    organization_id=user.organization_id
                )
