export type UserRole =
  | 'global_admin'
  | 'company_admin'
  | 'analyst'
  | 'employee'
  | 'GLOBAL_ADMIN'
  | 'COMPANY_ADMIN'
  | 'ANALYST'
  | 'EMPLOYEE';

export type Permission =
  | 'system.manage'
  | 'system.view'
  | 'organization.manage'
  | 'organization.view'
  | 'users.manage'
  | 'users.view'
  | 'campaigns.manage'
  | 'campaigns.view'
  | 'reviews.manage'
  | 'reviews.view'
  | 'audit.view'
  | 'reports.generate'
  | 'reports.view'
  | 'settings.manage'
  | 'settings.view'
  | 'webhooks.manage'
  | 'feature_flags.manage';

export interface RolePermissions {
  [key: string]: Permission[];
}

export const ROLE_PERMISSIONS: RolePermissions = {
  global_admin: [
    'system.manage', 'system.view',
    'organization.manage', 'organization.view',
    'users.manage', 'users.view',
    'campaigns.manage', 'campaigns.view',
    'reviews.manage', 'reviews.view',
    'audit.view', 'reports.generate', 'reports.view',
    'settings.manage', 'settings.view', 'webhooks.manage', 'feature_flags.manage',
  ],
  company_admin: [
    'system.manage', 'system.view',
    'organization.manage', 'organization.view',
    'users.manage', 'users.view',
    'campaigns.manage', 'campaigns.view',
    'reviews.manage', 'reviews.view',
    'audit.view', 'reports.generate', 'reports.view',
    'settings.manage', 'settings.view', 'webhooks.manage',
  ],
  analyst: [
    'system.view',
    'organization.view',
    'users.view',
    'campaigns.manage', 'campaigns.view',
    'reviews.manage', 'reviews.view',
    'audit.view',
    'reports.generate', 'reports.view',
    'settings.view',
  ],
  employee: [],
};

export const normalizeRole = (role: string | null | undefined): string => {
  return (role || '').toLowerCase();
};

export const getRolePermissions = (role: UserRole): Permission[] => {
  return ROLE_PERMISSIONS[normalizeRole(role)] || [];
};

export const hasPermission = (userRole: UserRole, permission: Permission): boolean => {
  const permissions = getRolePermissions(userRole);
  return permissions.includes(permission);
};
