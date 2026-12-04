from guardian.shortcuts import get_objects_for_user
from .context import (
    clear_current_organization_id,
    set_current_organization_id,
    set_deny_all_context,
)


class TenantMixin:
    """
    Mixin to enforce multi-tenant and object-level isolation in DRF ViewSets.
    Synchronizes DRF-authenticated user context (including force_authenticate in tests)
    prior to handler dispatch.
    """

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._sync_tenant_context(request.user)

    def _sync_tenant_context(self, user) -> None:
        if not user or not user.is_authenticated:
            set_deny_all_context()
            return

        org_id = getattr(user, "organization_id", None)
        role = getattr(user, "role", "")
        if org_id:
            set_current_organization_id(org_id)
        elif role == "GLOBAL_ADMIN" or getattr(user, "is_superuser", False):
            clear_current_organization_id()
        else:
            set_deny_all_context()

    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return self.queryset.none()

        self._sync_tenant_context(user)
        model = self.queryset.model
        is_global_admin = getattr(user, "role", "") == "GLOBAL_ADMIN" or getattr(
            user, "is_superuser", False
        )
        org_id = getattr(user, "organization_id", None)

        if is_global_admin:
            base_manager = getattr(model, "all_objects", model.objects)
            qs = base_manager.all()
        else:
            if not org_id:
                return self.queryset.none()
            qs = model.objects.all()
            if hasattr(model, "organization_id"):
                qs = qs.filter(organization_id=org_id)

        if model._meta.label_lower == "users.user":
            qs = qs.exclude(email="AnonymousUser")

        if getattr(user, "role", "") == "ANALYST":
            model_name = model._meta.model_name
            app_label = model._meta.app_label
            perm = f"{app_label}.view_{model_name}"

            analyst_qs = get_objects_for_user(user, perm, klass=qs)
            if analyst_qs.exists():
                return analyst_qs

            has_any_perms = get_objects_for_user(user, perm).exists()
            if has_any_perms:
                return analyst_qs

        return qs
