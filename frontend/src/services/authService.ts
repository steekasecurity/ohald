import { apiClient } from './apiClient';
import { apiEndpoints } from './apiEndpoints';
import { ApiResponse, AuthConfig, AuthUser, LoginResponse } from '@/types/api';

export class AuthService {
  async getAuthConfig(): Promise<ApiResponse<AuthConfig>> {
    return apiClient.get<AuthConfig>('/auth/config/');
  }

  async login(email: string, password: string): Promise<ApiResponse<LoginResponse>> {
    return apiClient.post<LoginResponse>(apiEndpoints.getUrl('login'), { email, password });
  }

  async loginWithMFA(
    email: string,
    password: string,
    totpCode: string
  ): Promise<ApiResponse<LoginResponse>> {
    return apiClient.post<LoginResponse>('/users/login_mfa/', { email, password, totpCode });
  }

  async getOIDCAuthorizeUrl(redirectUri: string): Promise<ApiResponse<{ authorization_url: string }>> {
    return apiClient.get<{ authorization_url: string }>(
      `/auth/oidc/authorize/?redirect_uri=${encodeURIComponent(redirectUri)}`
    );
  }

  async completeOIDCCallback(
    code: string,
    state: string,
    redirectUri: string
  ): Promise<ApiResponse<LoginResponse>> {
    return apiClient.post<LoginResponse>('/auth/oidc/callback/', {
      code,
      state,
      redirect_uri: redirectUri,
    });
  }

  async logout(): Promise<ApiResponse<void>> {
    return apiClient.post<void>(apiEndpoints.getUrl('logout'));
  }

  async getCurrentUser(): Promise<ApiResponse<AuthUser>> {
    return apiClient.get<AuthUser>(apiEndpoints.getUrl('me'));
  }

  async updateProfile(data: {
    name?: string;
    department?: string;
    title?: string;
    slack_id?: string | null;
    current_password?: string;
    new_password?: string;
  }): Promise<ApiResponse<AuthUser>> {
    return apiClient.patch<AuthUser>(apiEndpoints.getUrl('me'), data);
  }

  async verifyDeviceCode(userCode: string): Promise<ApiResponse<{ status: string; user_code: string }>> {
    return apiClient.post<{ status: string; user_code: string }>('/auth/device/verify/', {
      user_code: userCode,
    });
  }

  async setupTOTP(): Promise<ApiResponse<{ secret: string; otpauthUri: string }>> {
    return apiClient.post<{ secret: string; otpauthUri: string }>('/users/totp/setup/');
  }

  async verifyTOTP(code: string): Promise<ApiResponse<{ totp_enabled: boolean }>> {
    return apiClient.post<{ totp_enabled: boolean }>('/users/totp/verify/', { code });
  }

  async disableTOTP(code: string): Promise<ApiResponse<{ totp_enabled: boolean }>> {
    return apiClient.post<{ totp_enabled: boolean }>('/users/totp/disable/', { code });
  }

  async initiatePasskeyRegistration(): Promise<ApiResponse<any>> {
    throw new Error('Passkey registration is not enabled on this appliance.');
  }

  async completePasskeyRegistration(_credential: any): Promise<ApiResponse<void>> {
    throw new Error('Passkey registration is not enabled on this appliance.');
  }

  async getPasskeys(): Promise<ApiResponse<any[]>> {
    return { success: true, data: [] };
  }

  async deletePasskey(_id: string): Promise<ApiResponse<void>> {
    throw new Error('Passkey management is not enabled on this appliance.');
  }
}

export const authService = new AuthService();
