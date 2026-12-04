import pytest
import uuid
from apps.systems.models import System
from apps.core.context import set_current_organization_id

@pytest.mark.django_db
def test_model_level_isolation():
    """
    Proves that calling all() on a TenantModel restricted by context 
    only returns records for that organization.
    """
    org1 = uuid.uuid4()
    org2 = uuid.uuid4()
    
    # Create systems for different organizations
    System.objects.create(name="Sys Org 1", organization_id=org1, type=System.SystemType.SAAS)
    System.objects.create(name="Sys Org 2", organization_id=org2, type=System.SystemType.SAAS)
    
    # Verify that without context, we might see everything (Manager default logic)
    # Actually, our manager returns everything if org_id is None
    set_current_organization_id(None)
    assert System.objects.count() == 2
    
    # Set context to Org 1
    set_current_organization_id(org1)
    assert System.objects.count() == 1
    assert System.objects.first().name == "Sys Org 1"
    
    # Set context to Org 2
    set_current_organization_id(org2)
    assert System.objects.count() == 1
    assert System.objects.first().name == "Sys Org 2"
    
    # Test 'all_objects' bypass
    assert System.all_objects.count() == 2
