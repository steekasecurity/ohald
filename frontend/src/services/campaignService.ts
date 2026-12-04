import { apiClient } from './apiClient';
import { API_BASE_URL } from '@/config/api';
import { ApiResponse, PaginatedResponse } from '@/types/api';

export interface LiveCampaign {
  id: number | string;
  name: string;
  status: string;
  review_scope?: 'ALL_ACCESS' | 'PRIVILEGED_ONLY' | string;
  total_users: number;
  target_systems: Array<number | string>;
  metrics?: Record<string, any>;
  created_at?: string;
  updated_at?: string;
}

export interface ReviewRecommendation {
  id: number | string;
  campaign: number | string;
  user: string | null;
  user_name: string;
  user_email: string;
  user_id_external?: string | null;
  access_level: string;
  is_privileged?: boolean;
  ai_action: 'REVOKE' | 'DOWNGRADE' | 'APPROVE' | 'GRANT' | string;
  ai_citation: string;
  matching_evidence?: Record<string, any> | null;
  status: string;
  remediation_ticket_id?: string | null;
  remediation_verified?: boolean;
  expires_at?: string | null;
}

export interface PendingDeprovisioningItem {
  id: number | string;
  recommendation: number | string;
  user_name: string;
  user_email: string;
  system_name: string;
  status: 'PENDING' | 'LOCKED_BY_GUARDRAIL' | 'APPROVED' | 'EXECUTED' | 'FAILED' | 'REJECTED' | string;
  requested_at: string;
  approved_at?: string | null;
  execution_log?: Record<string, any> | null;
}

export interface CampaignScheduleRecord {
  id: number | string;
  name: string;
  frequency: 'DAILY' | 'WEEKLY' | 'MONTHLY' | 'QUARTERLY' | 'SEMI_ANNUAL' | string;
  review_scope?: 'ALL_ACCESS' | 'PRIVILEGED_ONLY' | string;
  target_systems: Array<number | string>;
  last_run?: string | null;
  next_run: string;
  is_active: boolean;
}

export interface CopilotResponse {
  query?: string;
  answer?: string;
  summary?: string;
  results?: Array<Record<string, any>>;
  intent?: string;
}

export class CampaignService {
  async getCampaigns(params?: { page?: number; limit?: number; status?: string }): Promise<PaginatedResponse<LiveCampaign>> {
    return apiClient.getPaginated<LiveCampaign>('/campaigns/', params);
  }

  async getCampaign(id: string | number): Promise<ApiResponse<LiveCampaign>> {
    return apiClient.get<LiveCampaign>(`/campaigns/${id}/`);
  }

  async startReviewNow(data: {
    name: string;
    system_ids: Array<number | string>;
    review_scope?: 'ALL_ACCESS' | 'PRIVILEGED_ONLY';
  }): Promise<ApiResponse<LiveCampaign>> {
    return apiClient.post<LiveCampaign>('/campaigns/start/', data);
  }

  async completeCampaign(id: string | number): Promise<ApiResponse<LiveCampaign>> {
    return apiClient.post<LiveCampaign>(`/campaigns/${id}/complete/`);
  }

  async deleteCampaign(id: string | number): Promise<ApiResponse<void>> {
    return apiClient.delete<void>(`/campaigns/${id}/`);
  }

  async downloadEvidencePack(id: string | number): Promise<void> {
    const token = localStorage.getItem('accessToken');
    const headers: Record<string, string> = {};
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    const resp = await fetch(`${API_BASE_URL}/campaigns/${id}/download_evidence_pack/`, {
      method: 'GET',
      headers,
    });
    if (!resp.ok) {
      throw new Error(`Failed to download evidence pack (HTTP ${resp.status})`);
    }
    const blob = await resp.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `Audit_Evidence_Pack_Campaign_${id}.zip`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  }

  async getRecommendations(params?: {
    campaign?: string | number;
    status?: string;
    ai_action?: string;
  }): Promise<PaginatedResponse<ReviewRecommendation>> {
    return apiClient.getPaginated<ReviewRecommendation>('/recommendations/', params);
  }

  async approveRecommendation(id: string | number, expiresAt?: string): Promise<ApiResponse<ReviewRecommendation>> {
    return apiClient.post<ReviewRecommendation>(
      `/recommendations/${id}/approve/`,
      expiresAt ? { expires_at: expiresAt } : {}
    );
  }

  async rejectRecommendation(id: string | number): Promise<ApiResponse<ReviewRecommendation>> {
    return apiClient.post<ReviewRecommendation>(`/recommendations/${id}/reject/`);
  }

  async revokeRecommendation(id: string | number): Promise<ApiResponse<ReviewRecommendation>> {
    return apiClient.post<ReviewRecommendation>(`/recommendations/${id}/revoke/`);
  }

  async downgradeRecommendation(
    id: string | number,
    targetRole: string = 'member'
  ): Promise<ApiResponse<ReviewRecommendation>> {
    return apiClient.post<ReviewRecommendation>(`/recommendations/${id}/downgrade/`, {
      target_role: targetRole,
    });
  }

  async batchApproveVerified(campaignId: string | number): Promise<ApiResponse<{ approved_count: number; remaining_exceptions: number }>> {
    return apiClient.post('/recommendations/batch-approve-verified/', { campaign_id: campaignId });
  }

  async getDeprovisioningQueue(): Promise<PaginatedResponse<PendingDeprovisioningItem>> {
    return apiClient.getPaginated<PendingDeprovisioningItem>('/deprovisioning/');
  }

  async approveDeprovisioning(id: string | number): Promise<ApiResponse<{ status: string }>> {
    return apiClient.post(`/deprovisioning/${id}/approve/`);
  }

  async executeDeprovisioning(id: string | number): Promise<ApiResponse<{ status: string }>> {
    return apiClient.post(`/deprovisioning/${id}/execute/`);
  }

  async rejectDeprovisioning(id: string | number): Promise<ApiResponse<{ status: string }>> {
    return apiClient.post(`/deprovisioning/${id}/reject/`);
  }

  async getSchedules(): Promise<PaginatedResponse<CampaignScheduleRecord>> {
    return apiClient.getPaginated<CampaignScheduleRecord>('/campaign-schedules/');
  }

  async createSchedule(data: {
    name: string;
    frequency: 'DAILY' | 'WEEKLY' | 'MONTHLY' | 'QUARTERLY' | 'SEMI_ANNUAL' | string;
    review_scope?: 'ALL_ACCESS' | 'PRIVILEGED_ONLY';
    target_systems: Array<number | string>;
    next_run: string;
    is_active?: boolean;
  }): Promise<ApiResponse<CampaignScheduleRecord>> {
    return apiClient.post<CampaignScheduleRecord>('/campaign-schedules/', data);
  }

  async updateSchedule(
    id: string | number,
    data: Partial<{
      name: string;
      frequency: string;
      review_scope: string;
      target_systems: Array<number | string>;
      next_run: string;
      is_active: boolean;
    }>
  ): Promise<ApiResponse<CampaignScheduleRecord>> {
    return apiClient.patch<CampaignScheduleRecord>(`/campaign-schedules/${id}/`, data);
  }

  async deleteSchedule(id: string | number): Promise<ApiResponse<void>> {
    return apiClient.delete<void>(`/campaign-schedules/${id}/`);
  }

  async askCopilot(query: string): Promise<ApiResponse<CopilotResponse>> {
    return apiClient.post<CopilotResponse>('/ask/', { query });
  }
}

export const campaignService = new CampaignService();
