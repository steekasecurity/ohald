"""Service layer for tenant-isolated User lifecycle operations."""

from django.db import transaction

from ..models import User


class UserService:
    """Handles atomic creation, updates, and deletion of User records."""

    def get_all_users(self, request_user: User):
        qs = User.objects.exclude(email="AnonymousUser")
        if request_user.is_staff or request_user.role == "GLOBAL_ADMIN":
            return qs
        return qs.filter(organization_id=request_user.organization_id)

    def get_user_by_id(self, user_id):
        return User.objects.get(id=user_id)

    @transaction.atomic
    def create_user(self, **kwargs) -> User:
        groups = kwargs.pop("groups", [])
        user_permissions = kwargs.pop("user_permissions", [])
        raw_password = kwargs.pop("password", None)
        if raw_password:
            user = User.objects.create_user(password=raw_password, **kwargs)
        else:
            user = User(**kwargs)
            user.set_unusable_password()
            user.save()
        if groups:
            user.groups.set(groups)
        if user_permissions:
            user.user_permissions.set(user_permissions)
        return user

    @transaction.atomic
    def update_user(self, user_or_id, **kwargs) -> User:
        user = user_or_id if isinstance(user_or_id, User) else self.get_user_by_id(user_or_id)
        raw_password = kwargs.pop("password", None)
        for key, value in kwargs.items():
            setattr(user, key, value)
        if raw_password:
            user.set_password(raw_password)
        user.save()
        return user

    @transaction.atomic
    def delete_user(self, user_or_id) -> None:
        user = user_or_id if isinstance(user_or_id, User) else self.get_user_by_id(user_or_id)
        user.delete()
