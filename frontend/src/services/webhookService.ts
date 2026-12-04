import { apiClient } from './apiClient';
import { Webhook, CreateWebhookRequest, ApiResponse, PaginatedResponse } from '@/types/api';

export class WebhookService {
  async getWebhooks(): Promise<PaginatedResponse<Webhook>> {
    return apiClient.getPaginated<Webhook>('/webhooks/');
  }

  async getWebhook(id: string): Promise<ApiResponse<Webhook>> {
    return apiClient.get<Webhook>(`/webhooks/${id}/`);
  }

  async createWebhook(data: CreateWebhookRequest): Promise<ApiResponse<Webhook>> {
    return apiClient.post<Webhook>('/webhooks/', data);
  }

  async updateWebhook(id: string, data: Partial<CreateWebhookRequest>): Promise<ApiResponse<Webhook>> {
    return apiClient.patch<Webhook>(`/webhooks/${id}/`, data);
  }

  async deleteWebhook(id: string): Promise<ApiResponse<void>> {
    return apiClient.delete<void>(`/webhooks/${id}/`);
  }

  async testWebhook(id: string): Promise<ApiResponse<{ status: string; http_status?: number }>> {
    return apiClient.post<{ status: string; http_status?: number }>(`/webhooks/${id}/test/`);
  }
}

export const webhookService = new WebhookService();
