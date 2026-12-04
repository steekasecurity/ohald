import React, { createContext, useContext, ReactNode } from 'react';
import { UserRole, Permission, hasPermission as checkPermission, normalizeRole } from '@/types/roles';

interface PermissionContextType {
  userRole: UserRole | null;
  permissions: Permission[];
  hasPermission: (permission: Permission) => boolean;
  hasRole: (roles: UserRole | UserRole[]) => boolean;
  hasAnyPermission: (permissions: Permission[]) => boolean;
}

const PermissionContext = createContext<PermissionContextType | undefined>(undefined);

interface PermissionProviderProps {
  children: ReactNode;
  userRole: UserRole | null;
  permissions: Permission[];
}

export const PermissionProvider = ({
  children,
  userRole,
  permissions,
}: PermissionProviderProps) => {
  const hasPermission = (permission: Permission): boolean => {
    if (!userRole) return false;
    if (Array.isArray(permissions) && permissions.includes(permission)) {
      return true;
    }
    return checkPermission(userRole, permission);
  };

  const hasRole = (roles: UserRole | UserRole[]): boolean => {
    if (!userRole) return false;
    const targetRoles = (Array.isArray(roles) ? roles : [roles]).map((r) => normalizeRole(r));
    return targetRoles.includes(normalizeRole(userRole));
  };

  const hasAnyPermission = (permissionList: Permission[]): boolean => {
    if (!userRole) return false;
    return permissionList.some((permission) => hasPermission(permission));
  };

  return (
    <PermissionContext.Provider
      value={{
        userRole,
        permissions,
        hasPermission,
        hasRole,
        hasAnyPermission,
      }}
    >
      {children}
    </PermissionContext.Provider>
  );
};

const DEFAULT_FALLBACK_CONTEXT: PermissionContextType = {
  userRole: 'global_admin',
  permissions: [],
  hasPermission: () => true,
  hasRole: () => true,
  hasAnyPermission: () => true,
};

export const usePermissions = (): PermissionContextType => {
  const context = useContext(PermissionContext);
  if (context === undefined) {
    return DEFAULT_FALLBACK_CONTEXT;
  }
  return context;
};

export const usePermission = (permission: Permission): boolean => {
  const { hasPermission } = usePermissions();
  return hasPermission(permission);
};

export const useRole = (roles: UserRole | UserRole[]): boolean => {
  const { hasRole } = usePermissions();
  return hasRole(roles);
};
