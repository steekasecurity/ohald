import pytest
import uuid
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from apps.systems.models import System, SystemAccount

@pytest.fixture
def org_id():
    return uuid.uuid4()

@pytest.fixture
def api_client(admin_user, org_id):
    client = APIClient()
    # Set org_id on admin user to satisfy TenantMixin
    admin_user.organization_id = org_id
    admin_user.role = 'GLOBAL_ADMIN' # Ensure they can see everything
    admin_user.save()
    
    refresh = RefreshToken.for_user(admin_user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    return client

@pytest.fixture
def system(db, org_id):
    return System.objects.create(
        name="Lifecycle Test",
        organization_id=org_id,
        type=System.SystemType.SAAS,
        status=System.SystemStatus.ACTIVE,
        credentials="{}"
    )

@pytest.fixture
def account(system, org_id):
    return SystemAccount.objects.create(
        system=system,
        organization_id=org_id,
        account_id="acc-123",
        name="Test Account",
        status=SystemAccount.AccountStatus.ACTIVE
    )

@pytest.mark.django_db
class TestLifecycleAPI:
    def test_disable_system(self, api_client, system):
        url = f"/api/systems/{system.id}/"
        response = api_client.patch(url, {"status": "INACTIVE"}, content_type="application/json")
        assert response.status_code == 200
        system.refresh_from_db()
        assert system.status == System.SystemStatus.INACTIVE

    def test_delete_system_cascades(self, api_client, system, account):
        assert SystemAccount.objects.filter(id=account.id).exists()
        url = f"/api/systems/{system.id}/"
        response = api_client.delete(url)
        assert response.status_code == 204
        assert not System.objects.filter(id=system.id).exists()
        assert not SystemAccount.objects.filter(id=account.id).exists()

    def test_disable_account(self, api_client, account):
        url = f"/api/accounts/{account.id}/"
        response = api_client.patch(url, {"status": "INACTIVE"}, content_type="application/json")
        assert response.status_code == 200
        account.refresh_from_db()
        assert account.status == SystemAccount.AccountStatus.INACTIVE

    def test_delete_account(self, api_client, account):
        url = f"/api/accounts/{account.id}/"
        response = api_client.delete(url)
        assert response.status_code == 204
        assert not SystemAccount.objects.filter(id=account.id).exists()
