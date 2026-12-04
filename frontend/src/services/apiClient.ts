import { ApiError, ApiResponse, PaginatedResponse } from '@/types/api';
import { API_BASE_URL } from '@/config/api';

class ApiClient {
  private baseURL: string;
  private defaultHeaders: Record<string, string>;

  constructor(baseURL: string = API_BASE_URL) {
    this.baseURL = baseURL;
    this.defaultHeaders = {
      'Content-Type': 'application/json',
    };
  }

  private buildQueryUrl(
    endpoint: string,
    params?: Record<string, string | number | boolean | undefined>
  ): string {
    if (!params) return endpoint;
    const searchParams = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== '' && value !== 'all') {
        searchParams.append(key, value.toString());
      }
    });
    const qs = searchParams.toString();
    if (!qs) return endpoint;
    return endpoint.includes('?') ? `${endpoint}&${qs}` : `${endpoint}?${qs}`;
  }

  private async trySilentRefresh(): Promise<string | null> {
    try {
      const resp = await fetch(`${this.baseURL}/token/refresh/`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      });
      if (!resp.ok) return null;
      const payload = await resp.json();
      if (payload?.access) {
        localStorage.setItem('accessToken', payload.access);
        return payload.access as string;
      }
    } catch {
      return null;
    }
    return null;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {},
    allowRefreshRetry: boolean = true
  ): Promise<ApiResponse<T>> {
    let url: string;
    let isTrustedApiTarget = true;
    const normalizedBase = this.baseURL.endsWith('/') ? this.baseURL.slice(0, -1) : this.baseURL;
    try {
      const parsedEndpoint = new URL(endpoint);
      if (
        !this.baseURL.startsWith('http') &&
        ['localhost', '127.0.0.1'].includes(parsedEndpoint.hostname) &&
        parsedEndpoint.pathname.startsWith(`${normalizedBase}/`)
      ) {
        url = `${parsedEndpoint.pathname}${parsedEndpoint.search}`;
        isTrustedApiTarget = true;
      } else {
        url = endpoint;
        const baseOrigin = this.baseURL.startsWith('http')
          ? new URL(this.baseURL).origin
          : window.location.origin;
        isTrustedApiTarget = parsedEndpoint.origin === baseOrigin;
      }
    } catch {
      url =
        endpoint === normalizedBase || endpoint.startsWith(`${normalizedBase}/`)
          ? endpoint
          : `${normalizedBase}${endpoint}`;
    }

    const headers: Record<string, string> = {
      ...(options.body instanceof FormData ? {} : this.defaultHeaders),
      ...((options.headers as Record<string, string>) || {}),
    };

    const token = localStorage.getItem('accessToken');
    if (token && isTrustedApiTarget) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    const config: RequestInit = {
      credentials: isTrustedApiTarget ? 'include' : 'same-origin',
      ...options,
      headers,
    };

    try {
      const response = await fetch(url, config);

      if (response.status === 401 && allowRefreshRetry && !endpoint.includes('/login')) {
        const refreshed = await this.trySilentRefresh();
        if (refreshed) {
          return this.request<T>(endpoint, options, false);
        }
      }

      if (!response.ok) {
        let errorData;
        try {
          errorData = await response.json();
          if (!errorData.message) {
            errorData = {
              message: errorData.error || errorData.detail || `HTTP ${response.status}`,
              error: errorData.error || 'api_error',
              statusCode: response.status,
              timestamp: new Date().toISOString(),
            };
          }
        } catch {
          errorData = {
            message: `Request failed with status ${response.status}: ${response.statusText}`,
            error: 'non_json_response',
            statusCode: response.status,
            timestamp: new Date().toISOString(),
          };
        }

        if (response.status === 401 && !endpoint.includes('/login')) {
          localStorage.removeItem('accessToken');
          localStorage.removeItem('refreshToken');
          if (window.location.pathname !== '/login') {
            window.location.href = '/login';
          }
        }
        throw new ApiError(errorData);
      }

      if (response.status === 204) {
        return { success: true, data: null } as ApiResponse<T>;
      }

      const data = await response.json();
      if (data && typeof data === 'object' && 'success' in data && 'data' in data) {
        return data as ApiResponse<T>;
      }
      return { success: true, data: data as T };
    } catch (error) {
      if (error instanceof ApiError) {
        throw error;
      }
      throw error instanceof Error ? error : new Error('An unknown error occurred');
    }
  }

  async get<T>(
    endpoint: string,
    params?: Record<string, string | number | boolean | undefined>
  ): Promise<ApiResponse<T>> {
    return this.request<T>(this.buildQueryUrl(endpoint, params), { method: 'GET' });
  }

  async post<T>(endpoint: string, data?: any): Promise<ApiResponse<T>> {
    const isFormData = data instanceof FormData;
    const body = isFormData ? data : data ? JSON.stringify(data) : undefined;
    return this.request<T>(endpoint, {
      method: 'POST',
      body,
      headers: isFormData ? {} : this.defaultHeaders,
    });
  }

  async put<T>(endpoint: string, data?: any): Promise<ApiResponse<T>> {
    return this.request<T>(endpoint, {
      method: 'PUT',
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  async patch<T>(endpoint: string, data?: any): Promise<ApiResponse<T>> {
    return this.request<T>(endpoint, {
      method: 'PATCH',
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  async delete<T>(endpoint: string): Promise<ApiResponse<T>> {
    return this.request<T>(endpoint, { method: 'DELETE' });
  }

  async getPaginated<T>(
    endpoint: string,
    params?: Record<string, string | number | boolean | undefined>
  ): Promise<PaginatedResponse<T>> {
    const url = this.buildQueryUrl(endpoint, params);
    const resp = await this.request<any>(url, { method: 'GET' });
    const raw = resp.data;

    if (Array.isArray(raw)) {
      return {
        success: true,
        data: raw as T[],
        pagination: { page: 1, limit: raw.length, total: raw.length, pages: 1 },
      };
    }
    if (raw && typeof raw === 'object' && Array.isArray(raw.results)) {
      const total = raw.count ?? raw.results.length;
      return {
        success: true,
        data: raw.results as T[],
        pagination: { page: 1, limit: raw.results.length, total, pages: 1 },
      };
    }
    if (raw && typeof raw === 'object' && Array.isArray(raw.data)) {
      return raw as PaginatedResponse<T>;
    }
    return {
      success: true,
      data: [],
      pagination: { page: 1, limit: 0, total: 0, pages: 0 },
    };
  }
}

export const apiClient = new ApiClient();
