import pytest
from apps.users.services import UserService
from ..factories import UserFactory

@pytest.mark.django_db
class TestUserService:
    def test_get_all_users(self):
        request_user = UserFactory()
        UserFactory.create_batch(3, organization_id=request_user.organization_id)
        service = UserService()
        users = service.get_all_users(request_user)
        assert len(users) == 4

    def test_get_user_by_id(self):
        user = UserFactory()
        service = UserService()
        found_user = service.get_user_by_id(user.id)
        assert found_user == user

    def test_create_user(self):
        service = UserService()
        user = service.create_user(email='test@example.com', name='Test User')
        assert user.email == 'test@example.com'
        assert user.name == 'Test User'

    def test_update_user(self):
        user = UserFactory()
        service = UserService()
        updated_user = service.update_user(user.id, name='New Name')
        assert updated_user.name == 'New Name'

    def test_delete_user(self):
        user = UserFactory()
        service = UserService()
        service.delete_user(user.id)
        with pytest.raises(user.__class__.DoesNotExist):
            service.get_user_by_id(user.id)
