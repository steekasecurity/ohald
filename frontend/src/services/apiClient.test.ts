import { describe, it, expect, vi, beforeEach } from 'vitest';
import { apiClient } from './apiClient';
import { ApiError } from '@/types/api';

// Mock global fetch
const mockFetch = vi.fn();
global.fetch = mockFetch;

// Mock localStorage
const mockLocalStorage = (() => {
  let store: Record<string, string> = {};
  return {
    getItem: (key: string) => store[key] || null,
    setItem: (key: string, value: string) => {
      store[key] = value.toString();
    },
    removeItem: (key: string) => {
      delete store[key];
    },
    clear: () => {
      store = {};
    },
  };
})();
Object.defineProperty(window, 'localStorage', { value: mockLocalStorage });

// Mock window.location for 401 redirect test
const { location } = window;
delete (window as any).location;
window.location = { ...location, href: '' };


describe('apiClient', () => {

  beforeEach(() => {
    mockFetch.mockClear();
    mockLocalStorage.clear();
    window.location.href = '';
  });

  describe('URL Construction', () => {
    it('should use the endpoint directly if it is an absolute URL', async () => {
      mockFetch.mockResolvedValue({
        ok: true,
        json: () => Promise.resolve({ success: true, data: { message: 'success' } }),
      });
      const absoluteUrl = 'http://example.com/api/test';
      await apiClient.get(absoluteUrl);
      expect(mockFetch).toHaveBeenCalledWith(absoluteUrl, expect.any(Object));
    });

    it('should prepend the baseURL for relative paths', async () => {
      mockFetch.mockResolvedValue({
        ok: true,
        json: () => Promise.resolve({ success: true, data: { message: 'success' } }),
      });
      const relativeUrl = '/test';
      await apiClient.get(relativeUrl);
      // The default baseURL is '/api' as per src/config/api.ts
      expect(mockFetch).toHaveBeenCalledWith('/api/test', expect.any(Object));
    });

    it('should not double-prefix relative paths that already start with /api/', async () => {
      mockFetch.mockResolvedValue({
        ok: true,
        json: () => Promise.resolve({ success: true, data: { message: 'success' } }),
      });
      await apiClient.post('/api/users/login/', { email: 'a@b.com', password: 'pw' });
      expect(mockFetch).toHaveBeenCalledWith('/api/users/login/', expect.any(Object));
    });
  });

  describe('Authorization Header', () => {
    it('should add the Authorization header if a token exists', async () => {
      mockLocalStorage.setItem('accessToken', 'test-token');
      mockFetch.mockResolvedValue({ ok: true, json: () => Promise.resolve({ success: true, data: {} }) });
      await apiClient.get('/test');
      const fetchOptions = mockFetch.mock.calls[0][1] as RequestInit;
      expect(fetchOptions.headers).toHaveProperty('Authorization', 'Bearer test-token');
    });

    it('should not add the Authorization header if no token exists', async () => {
        mockFetch.mockResolvedValue({ ok: true, json: () => Promise.resolve({ success: true, data: {} }) });
        await apiClient.get('/test');
        const fetchOptions = mockFetch.mock.calls[0][1] as RequestInit;
        expect(fetchOptions.headers).not.toHaveProperty('Authorization');
    });
  });

  describe('Error Handling', () => {
    it('should throw an ApiError for a non-OK response with JSON body', async () => {
      const errorPayload = { message: 'Not Found', error: 'not_found', statusCode: 404, timestamp: 'now' };
      mockFetch.mockResolvedValue({ ok: false, status: 404, statusText: 'Not Found', json: () => Promise.resolve(errorPayload) });

      await expect(apiClient.get('/test')).rejects.toThrow(ApiError);
      await expect(apiClient.get('/test')).rejects.toMatchObject({
          message: 'Not Found',
          error: 'not_found',
          statusCode: 404,
      });
    });

    it('should throw an ApiError for a non-OK response with non-JSON body', async () => {
        mockFetch.mockResolvedValue({ ok: false, status: 500, statusText: 'Internal Server Error', json: () => Promise.reject(new SyntaxError()) });
  
        await expect(apiClient.get('/test')).rejects.toThrow(ApiError);
        await expect(apiClient.get('/test')).rejects.toMatchObject({
            message: 'Request failed with status 500: Internal Server Error',
            error: 'non_json_response',
            statusCode: 500,
        });
      });

    it('should clear tokens and redirect on 401 error', async () => {
        const errorPayload = { message: 'Unauthorized', error: 'unauthorized', statusCode: 401, timestamp: 'now' };
        mockFetch.mockResolvedValue({ ok: false, status: 401, statusText: 'Unauthorized', json: () => Promise.resolve(errorPayload) });
        
        mockLocalStorage.setItem('accessToken', 'test-token');
        mockLocalStorage.setItem('refreshToken', 'test-refresh-token');
        
        await expect(apiClient.get('/test')).rejects.toThrow(ApiError);

        expect(mockLocalStorage.getItem('accessToken')).toBeNull();
        expect(mockLocalStorage.getItem('refreshToken')).toBeNull();
        expect(window.location.href).toBe('/login');
    });
  });

  describe('Success Handling', () => {
    it('should return the full ApiResponse on success', async () => {
        const successPayload = { message: 'Success!' };
        const apiResponse = { success: true, data: successPayload };
        mockFetch.mockResolvedValue({ ok: true, json: () => Promise.resolve(apiResponse) });

        const result = await apiClient.get('/test');
        expect(result).toEqual(apiResponse);
    });
  });
});
