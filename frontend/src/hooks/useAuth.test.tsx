import { renderHook, act, waitFor } from '@testing-library/react';
import { useAuth } from './useAuth';
import { authService } from '@/services/authService';
import { apiClient } from '@/services/apiClient';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, afterEach, vi } from 'vitest';

const localStorageMock = (function () {
  let store = {};
  return {
    getItem: function (key) {
      return store[key] || null;
    },
    setItem: function (key, value) {
      store[key] = value.toString();
    },
    clear: function () {
      store = {};
    },
    removeItem: function (key) {
      delete store[key];
    }
  };
})();

Object.defineProperty(window, 'localStorage', {
  value: localStorageMock
});

vi.mock('@/services/authService', () => ({
  authService: {
    login: vi.fn(),
    getCurrentUser: vi.fn(),
    logout: vi.fn(),
  }
}));

vi.mock('@/hooks/use-toast', () => ({
  useToast: () => ({
    toast: vi.fn(),
  }),
}));

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  return ({ children }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
};

describe('useAuth', () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

    it('should call invalidateQueries on successful login', async () => {

      const email = 'test@example.com';

      const password = 'password';

      const mockResponse = {

        data: {

          token: 'access-token',

          user: { id: '1', email, name: 'Test User', role: 'ANALYST' },

        },

      };

      (authService.login as vi.Mock).mockResolvedValue(mockResponse);

      const queryClient = new QueryClient({
          defaultOptions: {
              queries: {
                  retry: false,
              },
          },
      });

      const wrapper = ({ children }) => (
          <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
      );

      const invalidateQueriesSpy = vi.spyOn(queryClient, 'invalidateQueries');

      const { result } = renderHook(() => useAuth(), { wrapper });

      await act(async () => {

        await result.current.login({ email, password });

      });

      expect(invalidateQueriesSpy).toHaveBeenCalledWith({ queryKey: ['current-user'] });

    });

  

    it('should log out the user when getCurrentUser fails with 401', async () => {

      const email = 'test@example.com';

      const password = 'password';

      const loginMockResponse = {

        data: {

          token: 'access-token',

          user: { id: '1', email, name: 'Test User', role: 'ANALYST' },

        },

      };

      

      (authService.login as vi.Mock).mockResolvedValue(loginMockResponse);

      (authService.getCurrentUser as vi.Mock).mockRejectedValue(new Error('HTTP 401'));

  

      const { result, rerender } = renderHook(() => useAuth(), { wrapper: createWrapper() });

  

      await act(async () => {

        await result.current.login({ email, password });

      });

  

      rerender();

  

      await waitFor(() => {
          expect(authService.logout).toHaveBeenCalled();
          expect(localStorage.getItem('accessToken')).toBe(null);

      });

    });
});

