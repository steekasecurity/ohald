import pytest
from backend.tests.factories import SystemUserFactory, SystemAccountFactory
from apps.systems.models import SystemAccess

@pytest.mark.django_db
def test_system_access_entitlements_field():
    user = SystemUserFactory()
    account = SystemAccountFactory(system=user.system)
    
    access = SystemAccess.objects.create(
        user=user,
        account=account,
        resource_type='role',
        resource_id='admin-role-id',
        access_level='admin',
        entitlements=['s3:GetObject', 's3:PutObject'],
        metadata={'policy_arn': 'arn:aws:iam::123456789012:policy/AdminPolicy'}
    )
    
    access.refresh_from_db()
    assert access.entitlements == ['s3:GetObject', 's3:PutObject']
    assert access.metadata == {'policy_arn': 'arn:aws:iam::123456789012:policy/AdminPolicy'}

@pytest.mark.django_db
def test_system_access_entitlements_default_value():
    user = SystemUserFactory()
    access = SystemAccess.objects.create(
        user=user,
        resource_type='group',
        resource_id='group-id',
        access_level='member'
    )
    
    access.refresh_from_db()
    assert access.entitlements == []
    assert access.metadata == {}
