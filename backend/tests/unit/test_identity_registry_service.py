import pytest
from apps.systems.services.identity_registry import IdentityRegistryService
from apps.systems.models import System, SystemAccount, SystemUser, SystemAccess
from tests.factories import SystemFactory, SystemAccountFactory, SystemUserFactory
from django.utils import timezone
import uuid

@pytest.mark.django_db
class TestIdentityRegistryService:
    def test_register_account(self):
        org_id = uuid.uuid4()
        system = SystemFactory(organization_id=org_id)
        service = IdentityRegistryService()
        
        account = service.register_account(
            system=system,
            account_id="acc-123",
            name="Test Account",
            metadata={"env": "prod"}
        )
        
        assert account.account_id == "acc-123"
        assert account.name == "Test Account"
        assert account.system == system
        assert account.organization_id == org_id
        assert account.metadata == {"env": "prod"}

    def test_register_user(self):
        org_id = uuid.uuid4()
        system = SystemFactory(organization_id=org_id)
        account = SystemAccountFactory(system=system, organization_id=org_id)
        service = IdentityRegistryService()
        
        user = service.register_user(
            system=system,
            account=account,
            user_id="user-123",
            name="John Doe",
            email="john@example.com",
            user_type=SystemUser.UserType.HUMAN,
            status="ACTIVE",
            last_login=timezone.now(),
            raw_data={"foo": "bar"}
        )
        
        assert user.user_id == "user-123"
        assert user.name == "John Doe"
        assert user.email == "john@example.com"
        assert user.system == system
        assert user.account == account
        assert user.organization_id == org_id
        assert user.raw_data == {"foo": "bar"}

    def test_register_access(self):
        org_id = uuid.uuid4()
        system = SystemFactory(organization_id=org_id)
        account = SystemAccountFactory(system=system, organization_id=org_id)
        user = SystemUserFactory(system=system, account=account, organization_id=org_id)
        service = IdentityRegistryService()
        
        access = service.register_access(
            user=user,
            account=account,
            resource_type="group",
            resource_id="group-123",
            access_level="admin",
            entitlements=["read", "write"],
            metadata={"reason": "test"}
        )
        
        assert access.user == user
        assert access.account == account
        assert access.resource_type == "group"
        assert access.resource_id == "group-123"
        assert access.access_level == "admin"
        assert access.entitlements == ["read", "write"]
        assert access.organization_id == org_id

    def test_register_account_updates_existing(self):
        org_id = uuid.uuid4()
        system = SystemFactory(organization_id=org_id)
        account = SystemAccountFactory(system=system, account_id="acc-123", name="Old Name", organization_id=org_id)
        service = IdentityRegistryService()
        
        updated_account = service.register_account(
            system=system,
            account_id="acc-123",
            name="New Name",
            metadata={"env": "prod"}
        )
        
        assert updated_account.id == account.id
        assert updated_account.name == "New Name"
        assert updated_account.organization_id == org_id
