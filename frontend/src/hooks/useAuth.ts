import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { authService } from '@/services/authService';
import { featureFlagService } from '@/services/featureFlagService';
import { useToast } from '@/hooks/use-toast';

const safeGetToken = (): string | null => {
  try {
    return typeof localStorage !== 'undefined' && typeof localStorage.getItem === 'function'
      ? localStorage.getItem('accessToken')
      : null;
  } catch {
    return null;
  }
};

const safeSetToken = (token: string) => {
  try {
    if (typeof localStorage !== 'undefined' && typeof localStorage.setItem === 'function') {
      localStorage.setItem('accessToken', token);
    }
  } catch {
    // ignore storage errors
  }
};

const safeRemoveToken = () => {
  try {
    if (typeof localStorage !== 'undefined' && typeof localStorage.removeItem === 'function') {
      localStorage.removeItem('accessToken');
    }
  } catch {
    // ignore storage errors
  }
};

export const useAuth = () => {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const { data: user, isLoading: isUserLoading } = useQuery({
    queryKey: ['current-user'],
    queryFn: async () => {
      try {
        const response = await authService.getCurrentUser();
        return response.data;
      } catch {
        await logoutMutation.mutateAsync();
        return null;
      }
    },
    enabled: !!safeGetToken(),
  });

  const { data: featureFlags, isLoading: isFlagsLoading } = useQuery({
    queryKey: ['feature-flags'],
    queryFn: async () => {
      try {
        const response = await featureFlagService.getFeatureFlags();
        return response.data;
      } catch {
        return null;
      }
    },
    enabled: !!user,
  });

  const applySession = (response: any) => {
    if (response?.data?.token && !response.data.requiresMFA) {
      safeSetToken(response.data.token);
      if (response.data.user) {
        queryClient.setQueryData(['current-user'], response.data.user);
      }
      queryClient.invalidateQueries({ queryKey: ['current-user'] });
      if (response.data.featureFlags) {
        queryClient.setQueryData(['feature-flags'], response.data.featureFlags);
      }
    }
    return response;
  };

  const loginMutation = useMutation({
    mutationFn: (credentials: { email: string; password: string }) =>
      authService.login(credentials.email, credentials.password),
    onSuccess: (response) => {
      console.log('Login successful:', response);
      return applySession(response);
    },
    onError: (error) => {
      console.error('Login failed:', error);
    },
  });

  const mfaLoginMutation = useMutation({
    mutationFn: (credentials: { email: string; password: string; totpCode: string }) =>
      authService.loginWithMFA(credentials.email, credentials.password, credentials.totpCode),
    onSuccess: applySession,
  });

  const oidcCallbackMutation = useMutation({
    mutationFn: (params: { code: string; state: string; redirectUri: string }) =>
      authService.completeOIDCCallback(params.code, params.state, params.redirectUri),
    onSuccess: applySession,
  });

  const logoutMutation = useMutation({
    mutationFn: () => authService.logout(),
    onSuccess: () => {
      safeRemoveToken();
      queryClient.setQueryData(['current-user'], null);
      queryClient.setQueryData(['feature-flags'], null);
      queryClient.clear();
      toast({
        title: "Logged out",
        description: "You have been successfully logged out.",
      });
    },
  });

  return {
    user: user || null,
    featureFlags,
    userRole: user?.role || null,
    permissions: user?.permissions || [],
    organizationId: user?.organizationId ?? user?.organization_id ?? null,
    isAuthenticated: !!user,
    isLoading: isUserLoading || isFlagsLoading,
    login: loginMutation.mutateAsync,
    loginWithMFA: mfaLoginMutation.mutateAsync,
    completeOIDCCallback: oidcCallbackMutation.mutateAsync,
    logout: logoutMutation.mutate,
    isLoggingOut: logoutMutation.isPending,
  };
};
