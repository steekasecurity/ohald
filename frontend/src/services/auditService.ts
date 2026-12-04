import { apiClient } from './apiClient';
import { AuditLogEntry, ComplianceReport, ApiResponse, PaginatedResponse } from '@/types/api';

export class AuditService {
  async getAuditLog(params?: {
    page?: number;
    limit?: number;
    action?: string;
    q?: string;
  }): Promise<PaginatedResponse<AuditLogEntry>> {
    return apiClient.getPaginated<AuditLogEntry>('/auditlogs/', params);
  }

  async verifyLedger(): Promise<
    ApiResponse<{ verified: boolean; entries_checked: number; head_hash: string; status?: string }>
  > {
    return apiClient.get('/auditlogs/verify/');
  }

  async getDriftAlerts(): Promise<PaginatedResponse<any>> {
    return apiClient.getPaginated<any>('/drift-alerts/');
  }

  async resolveDriftAlert(id: string | number): Promise<ApiResponse<any>> {
    return apiClient.patch<any>(`/drift-alerts/${id}/`, { status: 'RESOLVED' });
  }

  async getWebhooks(): Promise<PaginatedResponse<any>> {
    return apiClient.getPaginated<any>('/webhooks/');
  }

  async getComplianceReports(): Promise<PaginatedResponse<ComplianceReport>> {
    const campaigns = await apiClient.getPaginated<any>('/campaigns/');
    const mapped: ComplianceReport[] = (campaigns.data || []).map((c: any) => ({
      id: String(c.id),
      name: `${c.name} - SOC2 Evidence Pack`,
      type: 'sox',
      description: `Signed PDF summary and CSV audit log (${c.total_users ?? 0} accounts)`,
      status: (c.status || 'ACTIVE').toLowerCase() === 'completed' ? 'completed' : 'pending',
      lastGenerated: c.created_at,
      params: { campaignId: c.id },
      downloadUrl: `/api/campaigns/${c.id}/download_evidence_pack/`,
    })) as any;
    return {
      success: true,
      data: mapped,
      pagination: campaigns.pagination,
    };
  }
}

export const auditService = new AuditService();
