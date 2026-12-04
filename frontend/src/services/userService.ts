import { apiClient } from './apiClient';
import { User, UserAccess, ApiResponse, PaginatedResponse } from '@/types/api';
import { UserRole, Permission } from '@/types/roles';

export interface ManagedUserRecord {
  id: string;
  email: string;
  name: string;
  role: 'GLOBAL_ADMIN' | 'COMPANY_ADMIN' | 'ANALYST' | 'EMPLOYEE' | string;
  organization_id?: string | null;
  department?: string;
  title?: string;
  slack_id?: string | null;
  permissions?: string[];
  is_active: boolean;
  totp_enabled?: boolean;
}

export interface OrganizationRecord {
  id: string;
  name: string;
  slack_notification_channel?: string | null;
  teams_notification_channel?: string | null;
  teams_tenant_id?: string | null;
  teams_client_id?: string | null;
  created_at?: string;
}

export class UserService {
  async getUsers(params?: {
    page?: number;
    limit?: number;
    department?: string;
    isActive?: boolean;
  }): Promise<PaginatedResponse<ManagedUserRecord & User>> {
    return apiClient.getPaginated<ManagedUserRecord & User>('/users/', params);
  }

  async getUser(id: string): Promise<ApiResponse<ManagedUserRecord & User>> {
    return apiClient.get<ManagedUserRecord & User>(`/users/${id}/`);
  }

  async createUser(data: {
    email: string;
    name: string;
    role: string;
    department?: string;
    title?: string;
    slack_id?: string;
    password?: string;
    is_active?: boolean;
  }): Promise<ApiResponse<ManagedUserRecord>> {
    return apiClient.post<ManagedUserRecord>('/users/', data);
  }

  async updateUser(
    id: string,
    data: Partial<{
      name: string;
      role: string;
      department: string;
      title: string;
      slack_id: string | null;
      is_active: boolean;
      permissions: string[];
    }>
  ): Promise<ApiResponse<ManagedUserRecord>> {
    return apiClient.patch<ManagedUserRecord>(`/users/${id}/`, data);
  }

  async deleteUser(id: string): Promise<ApiResponse<void>> {
    return apiClient.delete<void>(`/users/${id}/`);
  }

  async resetUserMfa(id: string): Promise<ApiResponse<{ status: string; totp_enabled: boolean }>> {
    return apiClient.post<{ status: string; totp_enabled: boolean }>(`/users/${id}/reset_mfa/`);
  }

  async getOrganizations(): Promise<PaginatedResponse<OrganizationRecord>> {
    return apiClient.getPaginated<OrganizationRecord>('/organizations/');
  }

  async updateOrganization(
    id: string,
    data: Partial<OrganizationRecord> & { teams_client_secret?: string }
  ): Promise<ApiResponse<OrganizationRecord>> {
    return apiClient.patch<OrganizationRecord>(`/organizations/${id}/`, data);
  }

  async getUserAccess(userId: string, params?: { systemId?: string }): Promise<PaginatedResponse<UserAccess>> {
    return apiClient.getPaginated<UserAccess>('/accounts/', { user: userId, ...params });
  }

  async updateUserAccess(
    _userId: string,
    accessId: string,
    data: { isActive: boolean; metadata?: Record<string, any> }
  ): Promise<ApiResponse<UserAccess>> {
    return apiClient.patch<UserAccess>(`/accounts/${accessId}/`, {
      status: data.isActive ? 'ACTIVE' : 'INACTIVE',
      ...(data.metadata ? { metadata: data.metadata } : {}),
    });
  }

  async revokeUserAccess(_userId: string, accessId: string): Promise<ApiResponse<void>> {
    return apiClient.delete<void>(`/accounts/${accessId}/`);
  }

  async getUserPermissions(userId: string): Promise<ApiResponse<Permission[]>> {
    const resp = await this.getUser(userId);
    return {
      success: resp.success,
      data: (resp.data?.permissions as Permission[]) || [],
    };
  }

  async updateUserRole(userId: string, role: UserRole): Promise<ApiResponse<any>> {
    return this.updateUser(userId, { role: role.toUpperCase() });
  }

  async getOrganizationUsers(_organizationId?: string): Promise<PaginatedResponse<ManagedUserRecord & User>> {
    return this.getUsers();
  }

  async inviteUserToOrganization(
    _organizationId: string,
    email: string,
    role: UserRole,
    name?: string,
    password?: string
  ): Promise<ApiResponse<ManagedUserRecord>> {
    return this.createUser({
      email,
      name: name || email.split('@')[0],
      role: role.toUpperCase(),
      password,
      is_active: true,
    });
  }
}

export const userService = new UserService();
