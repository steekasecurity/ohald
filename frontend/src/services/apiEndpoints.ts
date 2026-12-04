import { apiClient } from './apiClient';

type ApiEndpointMap = Record<string, string>;

const FALLBACK_ENDPOINTS: ApiEndpointMap = {
  login: '/users/login/',
  logout: '/users/logout/',
  me: '/users/me/',
  users: '/users/',
  user: '/users/{pk}/',
  'feature-flags': '/feature-flags/',
};

class ApiEndpoints {
  private endpoints: ApiEndpointMap = {};
  private loadPromise: Promise<void> | null = null;

  constructor() {
    if (import.meta.env.MODE !== 'test') {
      this.loadEndpoints();
    }
  }

  private async fetchEndpoints(): Promise<void> {
    try {
      const response = await apiClient.get<ApiEndpointMap>('/endpoints/');
      if (response && response.data) {
        this.endpoints = response.data;
      } else {
        throw new Error('No data in response from /endpoints/');
      }
    } catch (error) {
      console.error('Failed to load API endpoints:', error);
      throw error;
    }
  }

  public loadEndpoints(): Promise<void> {
    if (!this.loadPromise) {
      this.loadPromise = this.fetchEndpoints();
    }
    return this.loadPromise;
  }

  public getUrl(name: string, pk?: string | number): string {
    const hasLoaded = Object.keys(this.endpoints).length > 0;
    let url = this.endpoints[name] ?? (!hasLoaded ? FALLBACK_ENDPOINTS[name] : undefined);
    if (!url) {
      const errorMessage = `API endpoint '${name}' not found. Check if it is defined in the backend api_endpoints_view.`;
      console.error(errorMessage);
      if (import.meta.env.DEV) {
        throw new Error(errorMessage);
      }
      return '';
    }
    if (pk !== undefined && pk !== null) {
      url = url.replace('{pk}', String(pk)).replace('%7Bpk%7D', String(pk));
    }
    return url;
  }
}

export const apiEndpoints = new ApiEndpoints();
