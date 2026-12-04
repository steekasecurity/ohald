import { apiClient } from './apiClient';
import { System, CreateSystemRequest, UpdateSystemRequest, ApiResponse, PaginatedResponse } from '@/types/api';

export interface LifecycleActionItem {
  id: number | string;
  trigger?: 'JOINER' | 'MOVER' | 'LEAVER';
  event_type?: 'JOINER' | 'MOVER' | 'LEAVER';
  action_type: 'PROVISION' | 'REVOKE';
  user_email: string;
  system?: number | string;
  system_name?: string;
  target_system?: number | string;
  target_system_name?: string;
  access_level: string;
  status:
    | 'DRY_RUN_PLANNED'
    | 'PLANNED_DRY_RUN'
    | 'PENDING_APPROVAL'
    | 'LOCKED_BY_GUARDRAIL'
    | 'APPROVED'
    | 'EXECUTED'
    | 'RECONCILED'
    | 'ESCALATED_TO_JIRA'
    | 'FAILED'
    | 'REJECTED';
  dry_run: boolean;
  reason?: string;
  rationale?: string;
  ticket_id?: string | null;
  created_at: string;
}

export class SystemService {
  async getSystems(params?: { page?: number; limit?: number; type?: string }): Promise<PaginatedResponse<System>> {
    return apiClient.getPaginated<System>('/systems/', params);
  }

  async getSystem(id: string): Promise<ApiResponse<System>> {
    return apiClient.get<System>(`/systems/${id}/`);
  }

  async createSystem(data: CreateSystemRequest | Record<string, any>): Promise<ApiResponse<System>> {
    return apiClient.post<System>('/systems/', data);
  }

  async updateSystem(id: string, data: UpdateSystemRequest | Record<string, any>): Promise<ApiResponse<System>> {
    return apiClient.patch<System>(`/systems/${id}/`, data);
  }

  async deleteSystem(id: string): Promise<ApiResponse<void>> {
    return apiClient.delete<void>(`/systems/${id}/`);
  }

  async syncSystem(id: string): Promise<ApiResponse<{ status: string }>> {
    return apiClient.post<{ status: string }>(`/systems/${id}/sync/`);
  }

  async testConnection(id: string): Promise<ApiResponse<{ status: string; error?: string }>> {
    return apiClient.post<{ status: string; error?: string }>(`/systems/${id}/test_connection/`);
  }

  async getSystemTypes(): Promise<ApiResponse<any[]>> {
    return apiClient.get<any[]>('/systems/types/');
  }

  async generateConnector(data: Record<string, any>): Promise<ApiResponse<any>> {
    return apiClient.post<any>('/systems/generate_connector/', data);
  }

  async previewConnector(data: { manifest: Record<string, any>; credentials?: Record<string, any> }): Promise<ApiResponse<any>> {
    return apiClient.post<any>('/systems/preview_connector/', data);
  }

  async importHrisCsv(systemId: string, payload: { csv_text?: string; file?: File; preset?: string }): Promise<ApiResponse<any>> {
    if (payload.file) {
      const form = new FormData();
      form.append('file', payload.file);
      if (payload.preset) form.append('preset', payload.preset);
      return apiClient.post<any>(`/systems/${systemId}/import_hris_csv/`, form);
    }
    return apiClient.post<any>(`/systems/${systemId}/import_hris_csv/`, {
      csv_text: payload.csv_text,
      preset: payload.preset || 'rippling',
    });
  }

  async getLifecycleActions(params?: { status?: string }): Promise<PaginatedResponse<LifecycleActionItem>> {
    return apiClient.getPaginated<LifecycleActionItem>('/lifecycle-actions/', params);
  }

  async approveLifecycleAction(id: string | number): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/lifecycle-actions/${id}/approve/`);
  }

  async executeLifecycleAction(id: string | number): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/lifecycle-actions/${id}/execute/`);
  }

  async rejectLifecycleAction(id: string | number): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/lifecycle-actions/${id}/reject/`);
  }

  async simulateIdentityWebhook(
    systemId: string | number,
    payload: Record<string, any>
  ): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/webhooks/identity/${systemId}/simulate/`, payload);
  }

  async reconcileLifecycleTickets(): Promise<ApiResponse<any>> {
    return apiClient.post<any>('/lifecycle-actions/reconcile_tickets/');
  }

  async discoverSalesforceUser(systemId: string | number, sourceUser: string): Promise<ApiResponse<any>> {
    return apiClient.get<any>(`/systems/${systemId}/discover_salesforce_user/`, {
      source_user: sourceUser,
    });
  }

  async cloneSalesforceUser(
    systemId: string | number,
    payload: {
      source_user: string;
      target_email: string;
      target_first_name?: string;
      target_last_name?: string;
      dry_run?: boolean;
    }
  ): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/systems/${systemId}/clone_salesforce_user/`, payload);
  }

  async assignZoomPhone(
    systemId: string | number,
    payload: {
      user_email: string;
      preferred_area_code?: string;
      site_id?: string;
      phone_number?: string;
      dry_run?: boolean;
    }
  ): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/systems/${systemId}/assign_zoom_phone/`, payload);
  }

  async getWorkspaceAliasSignatureState(systemId: string | number): Promise<ApiResponse<any>> {
    return apiClient.get<any>(`/systems/${systemId}/workspace_alias_signature/`);
  }

  async manageWorkspaceAliasSignature(
    systemId: string | number,
    payload: Record<string, any>
  ): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/systems/${systemId}/workspace_alias_signature/`, payload);
  }

  async listWorkspaceAliases(
    systemId: string | number,
    userEmail: string
  ): Promise<ApiResponse<any>> {
    return apiClient.get<any>(`/systems/${systemId}/workspace_aliases/`, {
      user_email: userEmail,
    });
  }

  async manageWorkspaceAlias(
    systemId: string | number,
    payload: {
      action?: "add" | "remove";
      primary_email: string;
      alias_email: string;
      dry_run?: boolean;
    }
  ): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/systems/${systemId}/workspace_aliases/`, payload);
  }

  async requestSlackSync(systemId: string | number): Promise<ApiResponse<{ status: string; message?: string }>> {
    return apiClient.post<{ status: string; message?: string }>(`/systems/${systemId}/request_slack_sync/`);
  }

  async submitManualEvidence(
    systemId: string | number,
    payload: {
      csv_text?: string;
      users_text?: string;
      file?: File;
      auto_approve?: boolean;
      evidence_url?: string;
    }
  ): Promise<ApiResponse<any>> {
    if (payload.file) {
      const form = new FormData();
      form.append('file', payload.file);
      if (payload.auto_approve !== undefined) {
        form.append('auto_approve', String(payload.auto_approve));
      }
      if (payload.evidence_url) {
        form.append('evidence_url', payload.evidence_url);
      }
      return apiClient.post<any>(`/systems/${systemId}/submit_manual_evidence/`, form);
    }
    return apiClient.post<any>(`/systems/${systemId}/submit_manual_evidence/`, payload);
  }

  async getDiscoveredSystems(): Promise<PaginatedResponse<any>> {
    return apiClient.getPaginated<any>('/discovered-systems/');
  }

  async ignoreDiscoveredSystem(id: string | number): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/discovered-systems/${id}/ignore/`);
  }

  async getVerifications(): Promise<PaginatedResponse<any>> {
    return apiClient.getPaginated<any>('/verifications/');
  }

  async approveVerification(id: string | number): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/verifications/${id}/approve/`);
  }

  async rejectVerification(id: string | number): Promise<ApiResponse<any>> {
    return apiClient.post<any>(`/verifications/${id}/reject/`);
  }

  async getPolicies(): Promise<PaginatedResponse<any>> {
    return apiClient.getPaginated<any>('/policies/');
  }

  async createPolicy(data: Record<string, any>): Promise<ApiResponse<any>> {
    return apiClient.post<any>('/policies/', data);
  }

  async updatePolicy(id: string | number, data: Record<string, any>): Promise<ApiResponse<any>> {
    return apiClient.patch<any>(`/policies/${id}/`, data);
  }

  async deletePolicy(id: string | number): Promise<ApiResponse<void>> {
    return apiClient.delete<void>(`/policies/${id}/`);
  }
}

export const systemService = new SystemService();
