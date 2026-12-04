export interface FeatureFlags {
  enablePasskeys: boolean;
  enableAdvancedReporting: boolean;
  enableBulkOperations: boolean;
  enableNewUI: boolean;
  enableWebhooks: boolean;
  enableCSVExport: boolean;
  enableRealTimeAlerts: boolean;
  enableMFA: boolean;
  enableAuditLog: boolean;
  enableSystemConnectors: boolean;
}

export type FeatureFlagKey = keyof FeatureFlags;

export const DEFAULT_FEATURE_FLAGS: FeatureFlags = {
  enablePasskeys: false,
  enableAdvancedReporting: true,
  enableBulkOperations: true,
  enableNewUI: true,
  enableWebhooks: true,
  enableCSVExport: true,
  enableRealTimeAlerts: true,
  enableMFA: true,
  enableAuditLog: true,
  enableSystemConnectors: true,
};
