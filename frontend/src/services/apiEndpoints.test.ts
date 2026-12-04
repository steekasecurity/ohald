import { describe, it, expect, vi, beforeEach } from 'vitest';
import { apiClient } from './apiClient';
import { apiEndpoints as realApiEndpoints } from './apiEndpoints';

// Mock the entire module to control the singleton instance
vi.mock('./apiEndpoints', async (importOriginal) => {
  const original = await importOriginal();
  // Create a new instance for testing, but we also need the class definition
  // This is tricky. Let's just mock the apiClient and reset the state of the real singleton.
  return {
    ...original,
  };
});

// Mock the apiClient used by apiEndpoints
vi.mock('./apiClient', () => ({
  apiClient: {
    get: vi.fn(),
  },
}));

const mockEndpoints = {
  login: 'http://localhost:8000/api/users/login/',
  users: 'http://localhost:8000/api/users/',
  user: 'http://localhost:8000/api/users/{pk}/',
};

describe('apiEndpoints service', () => {

  beforeEach(async () => {
    // Reset mocks before each test
    vi.resetAllMocks();

    // Reset the internal state of the singleton instance before each test
    // This is necessary because it's a singleton and state persists between tests.
    (realApiEndpoints as any).loadPromise = null;
    (realApiEndpoints as any).endpoints = {};

    // Mock a successful response from the API
    (apiClient.get as vi.Mock).mockResolvedValue({
      success: true,
      data: mockEndpoints,
    });
    
    // Ensure endpoints are loaded before tests that rely on them run.
    await realApiEndpoints.loadEndpoints();
  });
  
  it('should fetch and store endpoints on load', () => {
    expect(apiClient.get).toHaveBeenCalledWith('/endpoints/');
    expect(apiClient.get).toHaveBeenCalledTimes(1);
    expect((realApiEndpoints as any).endpoints).toEqual(mockEndpoints);
  });

  it('should return the correct URL for a simple endpoint', () => {
    const url = realApiEndpoints.getUrl('login');
    expect(url).toBe(mockEndpoints.login);
  });

  it('should return the correct URL and replace the {pk} placeholder', () => {
    const url = realApiEndpoints.getUrl('user', '123-abc');
    expect(url).toBe('http://localhost:8000/api/users/123-abc/');
  });
  
  it('should throw an error in dev mode for a non-existent endpoint', () => {
    // Vitest sets import.meta.env.DEV to true by default
    expect(() => {
      realApiEndpoints.getUrl('nonexistent');
    }).toThrow("API endpoint 'nonexistent' not found. Check if it is defined in the backend api_endpoints_view.");
  });

  it('should only fetch endpoints once across multiple calls', async () => {
    // The first call was in the beforeEach hook
    await realApiEndpoints.loadEndpoints();
    await realApiEndpoints.loadEndpoints();
    
    // apiClient.get should still only have been called once due to the singleton promise pattern
    expect(apiClient.get).toHaveBeenCalledTimes(1);
  });

  it('should handle API failure during loading', async () => {
    // Reset internal state and mock a failure for this specific test
    (realApiEndpoints as any).loadPromise = null;
    (realApiEndpoints as any).endpoints = {};
    vi.resetAllMocks();
    
    const testError = new Error('Network Failure');
    (apiClient.get as vi.Mock).mockRejectedValue(testError);

    // We expect the promise to reject, and we await it to ensure Vitest catches the rejection.
    await expect(realApiEndpoints.loadEndpoints()).rejects.toThrow('Network Failure');
  });

});
