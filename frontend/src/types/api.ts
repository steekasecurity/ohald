export interface ApiResponse<T> {
  data: T | null;
  message?: string;
  success: boolean;
}

export interface PaginatedResponse<T> {
  data: T[];
  pagination: {
    page: number;
    limit: number;
    total: number;
    pages: number;
  };
  success: boolean;
}

export class ApiError extends Error {
  error: string;
  statusCode: number;
  timestamp: string;

  constructor(data: { message: string; error: string; statusCode: number; timestamp:string }) {
    super(data.message);
    this.name = 'ApiError';
    this.error = data.error;
    this.statusCode = data.statusCode;
    this.timestamp = data.timestamp;
  }
}

export interface AuthUser {
  id: string;
  email: string;
  name: string;
  role: "global_admin" | "company_admin" | "analyst" | "GLOBAL_ADMIN" | "COMPANY_ADMIN" | "ANALYST";
  organizationId?: string | null;
  organization_id?: string | null;
  permissions: string[];
  totp_enabled?: boolean;
}

export interface AuthConfig {
  passwordLoginEnabled: boolean;
  oidcEnabled: boolean;
  oidcProviderName: string;
  mfaAvailable: boolean;
}

export interface LoginResponse {
  token: string;
  user: AuthUser;
  featureFlags: any; // Replace with a proper FeatureFlags type
  requiresMFA: boolean;
}

export interface System {
  id: string;
  name: string;
  type: "HRIS" | "SaaS_CRM" | "IaaS" | "LDAP" | "CSV" | "Custom";
  status: "connected" | "pending" | "error" | "disconnected";
  connectionConfig: object;
  isSystemOfTruth: boolean;
  lastSyncAt: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface User {
  id: string;
  employeeId: string | null;
  name: string;
  email: string;
  department: string | null;
  role: string | null;
  isActive: boolean;
  lastActivityAt: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface UserAccess {
  id: string;
  userId: string;
  systemId: string;
  accessLevel: string;
  grantedAt: string;
  grantedBy: string | null;
  lastUsedAt: string | null;
  isActive: boolean;
  metadata: object | null;
}

export interface Campaign {
  id: string;
  name: string;
  description: string | null;
  status: "draft" | "running" | "paused" | "completed" | "error";
  frequency: "weekly" | "monthly" | "quarterly" | "annually" | "custom";
  targetSystems: string[];
  schedule: { startDate: string; startTime: string; cronExpression: string | null };
  nextRunAt: string | null;
  lastRunAt: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface AuditLogEntry {
  id: string;
  action: string;
  entityType: string;
  entityId: string;
  userId: string | null;
  systemId: string | null;
  metadata: object;
  ipAddress: string | null;
  userAgent: string | null;
  createdAt: string;
}

export interface Webhook {
  id: string;
  name: string;
  url: string;
  service: "slack" | "teams" | "discord" | "generic";
  status: "connected" | "error" | "pending";
  events: string[];
  lastTriggered: string | null;
  createdAt: string;
}

export interface ComplianceReport {
  id: string;
  name: string;
  type: string;
  params: object;
  downloadUrl?: string;
}