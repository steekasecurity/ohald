
import { ReactNode } from 'react';
import { useRole } from '@/contexts/PermissionContext';
import { UserRole } from '@/types/roles';

interface RoleGateProps {
  roles: UserRole | UserRole[];
  children: ReactNode;
  fallback?: ReactNode;
}

export const RoleGate = ({ roles, children, fallback = null }: RoleGateProps) => {
  const hasRole = useRole(roles);
  
  return hasRole ? <>{children}</> : <>{fallback}</>;
};
