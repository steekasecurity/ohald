from django.contrib import admin
from .models import System, SystemUser, SystemAccount, SystemGroup, SystemAccess, SystemSyncRequest

@admin.register(System)
class SystemAdmin(admin.ModelAdmin):
    list_display = ('name', 'type', 'connector_type', 'status', 'is_system_of_truth', 'last_sync')
    search_fields = ('name',)
    list_filter = ('type', 'status', 'connector_type', 'is_system_of_truth')
    exclude = ('credentials',)

@admin.register(SystemUser)
class SystemUserAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'system', 'user_id', 'status', 'department', 'title')
    search_fields = ('name', 'email', 'user_id')
    list_filter = ('system', 'status', 'department')

@admin.register(SystemAccount)
class SystemAccountAdmin(admin.ModelAdmin):
    list_display = ('name', 'account_id', 'system')
    search_fields = ('name', 'account_id')

@admin.register(SystemGroup)
class SystemGroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'group_id', 'system')
    search_fields = ('name',)

@admin.register(SystemAccess)
class SystemAccessAdmin(admin.ModelAdmin):
    list_display = ('user', 'resource_type', 'resource_id', 'access_level')
    search_fields = ('resource_id',)

@admin.register(SystemSyncRequest)
class SystemSyncRequestAdmin(admin.ModelAdmin):
    list_display = ('system', 'status', 'requester', 'retry_count', 'created_at', 'updated_at')
    list_filter = ('status', 'system')
