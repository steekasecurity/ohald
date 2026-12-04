"""RBAC, Segregation-of-Duties, and object-level permission classes."""

from guardian.shortcuts import get_objects_for_user
from rest_framework import permissions


class IsSecurityAnalyst(permissions.BasePermission):
    """Allow security gate operations only to GLOBAL_ADMIN or ANALYST (STRIDE SoD)."""

    ALLOWED_ROLES = ("GLOBAL_ADMIN", "ANALYST")

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                getattr(user, "is_superuser", False)
                or getattr(user, "role", None) in self.ALLOWED_ROLES
            )
        )


class IsCompanyOrGlobalAdmin(permissions.BasePermission):
    """Allow administrative mutations to GLOBAL_ADMIN or COMPANY_ADMIN."""

    ADMIN_ROLES = ("GLOBAL_ADMIN", "COMPANY_ADMIN")

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                getattr(user, "is_superuser", False)
                or getattr(user, "role", None) in self.ADMIN_ROLES
            )
        )


class IsGovernanceUser(permissions.BasePermission):
    """Allow console operations to authenticated non-EMPLOYEE users."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                getattr(user, "is_superuser", False)
                or getattr(user, "role", None) != "EMPLOYEE"
            )
        )


class IsGlobalAdmin(permissions.BasePermission):
    """Allow access exclusively to platform-wide GLOBAL_ADMIN users."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                getattr(user, "is_superuser", False)
                or getattr(user, "role", None) == "GLOBAL_ADMIN"
            )
        )


class ObjectPermission(permissions.BasePermission):
    """Extensible object-level access control backed by django-guardian."""

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "is_superuser", False) or getattr(user, "role", None) in (
            "GLOBAL_ADMIN",
            "COMPANY_ADMIN",
        ):
            return True

        model_name = obj._meta.model_name
        app_label = obj._meta.app_label
        if request.method in permissions.SAFE_METHODS:
            return user.has_perm(f"{app_label}.view_{model_name}", obj)
        return user.has_perm(f"{app_label}.change_{model_name}", obj)


__all__ = [
    "IsSecurityAnalyst",
    "IsCompanyOrGlobalAdmin",
    "IsGovernanceUser",
    "IsGlobalAdmin",
    "ObjectPermission",
    "get_objects_for_user",
]
