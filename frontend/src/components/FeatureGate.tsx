
import { ReactNode } from 'react';
import { useFeatureFlag } from '@/contexts/FeatureFlagContext';
import { FeatureFlagKey } from '@/types/featureFlags';

interface FeatureGateProps {
  flag: FeatureFlagKey;
  children: ReactNode;
  fallback?: ReactNode;
}

export const FeatureGate = ({ flag, children, fallback = null }: FeatureGateProps) => {
  const isEnabled = useFeatureFlag(flag);
  
  return isEnabled ? <>{children}</> : <>{fallback}</>;
};
