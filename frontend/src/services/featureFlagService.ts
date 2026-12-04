import { apiClient } from './apiClient';
import { apiEndpoints } from './apiEndpoints';
import { ApiResponse } from '@/types/api';
import { FeatureFlags } from '@/types/featureFlags';

export class FeatureFlagService {
  async getFeatureFlags(): Promise<ApiResponse<FeatureFlags>> {
    return apiClient.get<FeatureFlags>(apiEndpoints.getUrl('feature-flags'));
  }

  async updateFeatureFlags(flags: Partial<FeatureFlags>): Promise<ApiResponse<FeatureFlags>> {
    return apiClient.put<FeatureFlags>(apiEndpoints.getUrl('feature-flags'), flags);
  }
}

export const featureFlagService = new FeatureFlagService();