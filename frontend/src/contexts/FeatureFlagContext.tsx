
import React, { createContext, useContext, ReactNode } from 'react';
import { FeatureFlags, FeatureFlagKey, DEFAULT_FEATURE_FLAGS } from '@/types/featureFlags';

interface FeatureFlagContextType {
  flags: FeatureFlags;
  hasFeature: (flag: FeatureFlagKey) => boolean;
  isLoading: boolean;
}

const FeatureFlagContext = createContext<FeatureFlagContextType | undefined>(undefined);

interface FeatureFlagProviderProps {
  children: ReactNode;
  flags?: Partial<FeatureFlags>;
  isLoading?: boolean;
}

export const FeatureFlagProvider = ({ 
  children, 
  flags = {}, 
  isLoading = false 
}: FeatureFlagProviderProps) => {
  const mergedFlags = { ...DEFAULT_FEATURE_FLAGS, ...flags };

  const hasFeature = (flag: FeatureFlagKey): boolean => {
    return mergedFlags[flag] || false;
  };

  return (
    <FeatureFlagContext.Provider value={{ 
      flags: mergedFlags, 
      hasFeature, 
      isLoading 
    }}>
      {children}
    </FeatureFlagContext.Provider>
  );
};

export const useFeatureFlags = (): FeatureFlagContextType => {
  const context = useContext(FeatureFlagContext);
  if (context === undefined) {
    throw new Error('useFeatureFlags must be used within a FeatureFlagProvider');
  }
  return context;
};

export const useFeatureFlag = (flag: FeatureFlagKey): boolean => {
  const { hasFeature } = useFeatureFlags();
  return hasFeature(flag);
};
