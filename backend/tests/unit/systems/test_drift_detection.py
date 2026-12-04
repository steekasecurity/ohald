import pytest
from apps.systems.models import SystemUser
from apps.audit.models import DriftAlert
from apps.systems.services.identity_registry import IdentityRegistryService

@pytest.mark.django_db
class TestContinuousDriftDetection:
    """
    Tests for Phase 13.3: Continuous Drift Detection.
    """

    def test_out_of_band_high_privilege_access_triggers_drift_alert(self, system_factory, user_factory):
        # 1. Setup
        system = system_factory.create(name="AWS Prod", type="SAAS")
        hris = system_factory.create(name="Workday", is_system_of_truth=True)
        
        user_factory.create(email="hacker@test.com", name="Hacker")

        registry = IdentityRegistryService()
        
        # Initially, the user has NO access.

        # 2. Act: Sync detects new high-privilege access that wasn't approved by Ohlad
        # (We simulate this by calling the registry directly with a new Admin role)
        user_record = registry.register_user(
            system=system,
            account=None,
            user_id="hacker-123",
            name="Hacker",
            email="hacker@test.com",
            status="active"
        )
        
        registry.register_access(
            user=user_record,
            account=None,
            resource_type='role',
            resource_id='AdministratorAccess',
            access_level='AdministratorAccess'
        )

        # 3. Assertions
        # An alert should be generated because this is a new Admin access
        alert = DriftAlert.objects.filter(user_email="hacker@test.com", system=system).first()
        assert alert is not None
        assert alert.risk_level in ['HIGH', 'CRITICAL']
        assert alert.status == 'OPEN'
