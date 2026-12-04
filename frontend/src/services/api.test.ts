import { authService } from './authService';
import { apiClient } from './apiClient';
import { apiEndpoints } from './apiEndpoints';
import { describe, it, expect, afterEach, vi } from 'vitest';

vi.mock('./apiClient');
vi.mock('./apiEndpoints');

describe('AuthService', () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it('should call the login endpoint with the correct payload', async () => {
    const email = 'test@example.com';
    const password = 'password';
    const mockResponse = {
      access: 'access-token',
      refresh: 'refresh-token',
      user: { id: '1', email, name: 'Test User', role: 'ANALYST' },
    };
    
    (apiClient.post as vi.Mock).mockResolvedValue({ data: mockResponse });
    (apiEndpoints.getUrl as vi.Mock).mockReturnValue('/api/users/login/');

    const result = await authService.login(email, password);

    expect(apiEndpoints.getUrl).toHaveBeenCalledWith('login');
    expect(apiClient.post).toHaveBeenCalledWith('/api/users/login/', { email, password });
    expect(result.data).toEqual(mockResponse);
  });

  it('should call the logout endpoint', async () => {
    (apiClient.post as vi.Mock).mockResolvedValue({ data: null });
    (apiEndpoints.getUrl as vi.Mock).mockReturnValue('/api/users/logout/');

    await authService.logout();

    expect(apiEndpoints.getUrl).toHaveBeenCalledWith('logout');
    expect(apiClient.post).toHaveBeenCalledWith('/api/users/logout/');
  });

  it('should call the me endpoint', async () => {
    const mockResponse = { id: '1', email: 'test@example.com', name: 'Test User', role: 'ANALYST' };
    (apiClient.get as vi.Mock).mockResolvedValue({ data: mockResponse });
    (apiEndpoints.getUrl as vi.Mock).mockReturnValue('/api/users/me/');

    const result = await authService.getCurrentUser();

    expect(apiEndpoints.getUrl).toHaveBeenCalledWith('me');
    expect(apiClient.get).toHaveBeenCalledWith('/api/users/me/');
    expect(result.data).toEqual(mockResponse);
  });
});
