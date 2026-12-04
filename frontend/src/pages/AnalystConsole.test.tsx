import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";

import SystemConnectors from "./SystemConnectors";
import ReviewDetails from "./ReviewDetails";
import Index from "./Index";
import { AuditLogTable } from "@/components/AuditLogTable";
import { hasPermission } from "@/types/roles";
import { PermissionProvider } from "@/contexts/PermissionContext";
import { systemService } from "@/services/systemService";
import { campaignService } from "@/services/campaignService";
import { auditService } from "@/services/auditService";

vi.mock("@/components/Layout", () => ({
  Layout: ({ children }: { children: React.ReactNode }) => <div data-testid="layout">{children}</div>,
}));

vi.mock("@/hooks/use-toast", () => ({
  useToast: () => ({ toast: vi.fn() }),
}));

const renderWithProviders = (ui: React.ReactElement) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
};

describe("Analyst Web Console Production Readiness", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("normalizes uppercase Django RBAC roles for Security Analysts and Admins", () => {
    expect(hasPermission("ANALYST" as any, "system.view")).toBe(true);
    expect(hasPermission("ANALYST" as any, "system.manage")).toBe(false);
    expect(hasPermission("GLOBAL_ADMIN" as any, "settings.manage")).toBe(true);
    expect(hasPermission("COMPANY_ADMIN" as any, "system.manage")).toBe(true);
    expect(hasPermission("COMPANY_ADMIN" as any, "campaigns.manage")).toBe(true);
  });

  it("renders SystemConnectors with Near-Real-Time Connector Studio & Rippling CSV actions without crashing", async () => {
    vi.spyOn(systemService, "getSystems").mockResolvedValue({
      success: true,
      data: [
        {
          id: "1",
          name: "Rippling HRIS",
          type: "HRIS",
          connector_type: "HRIS_CSV",
          status: "ACTIVE",
          is_system_of_truth: true,
          last_sync: null,
        } as any,
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });
    vi.spyOn(systemService, "getSystemTypes").mockResolvedValue({
      success: true,
      data: [["GOOGLE_WORKSPACE", "Google Workspace"], ["HRIS_CSV", "HRIS CSV"]] as any,
    });
    vi.spyOn(systemService, "getLifecycleActions" as any).mockResolvedValue({
      success: true,
      data: [
        {
          id: 99,
          trigger: "LEAVER",
          action_type: "REVOKE",
          user_email: "ex-emp@corp.example",
          system_name: "GitHub Org",
          access_level: "__ACCOUNT__",
          status: "APPROVED",
          dry_run: false,
          reason: "HRIS termination kill-switch",
          created_at: "2026-11-13T00:00:00Z",
        },
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });

    renderWithProviders(<SystemConnectors />);

    await waitFor(() => {
      expect(screen.getByText("Rippling HRIS")).toBeInTheDocument();
    });
    expect(screen.getByText(/Connector Studio/i)).toBeInTheDocument();
    expect(screen.getByText(/Import HRIS CSV/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Edit Rippling HRIS")).toBeInTheDocument();
    expect(screen.getByLabelText("IdP Webhook for Rippling HRIS")).toBeInTheDocument();
    expect(screen.getByText(/POST \/api\/webhooks\/identity\/1\//i)).toBeInTheDocument();
    expect(screen.getByText(/Reconcile Jira Tickets/i)).toBeInTheDocument();
    expect(screen.getByText(/Execute Now/i)).toBeInTheDocument();
  });

  it("renders AuditLogTable against live /auditlogs/ entries without ReferenceError", async () => {
    vi.spyOn(auditService, "getAuditLog").mockResolvedValue({
      success: true,
      data: [
        {
          id: "42",
          timestamp: "2026-11-12T12:00:00Z",
          event_type: "jit_access.approved",
          outcome: "SUCCESS",
          entry_hash: "abcdef1234567890abcdef1234567890",
          metadata: { requester: "dev@corp.example", access_level: "PowerUserAccess" },
        } as any,
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });

    renderWithProviders(<AuditLogTable />);

    await waitFor(() => {
      expect(screen.getAllByText("jit_access.approved").length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText(/abcdef12/i)).toBeInTheDocument();
  });

  it("renders live system and campaign counts on Overview Index instead of hardcoded 2,847 mock numbers", async () => {
    vi.spyOn(systemService, "getSystems").mockResolvedValue({
      success: true,
      data: [{ id: "1", name: "Google Workspace" } as any, { id: "2", name: "GitHub" } as any],
      pagination: { page: 1, limit: 10, total: 2, pages: 1 },
    });
    vi.spyOn(campaignService, "getCampaigns").mockResolvedValue({
      success: true,
      data: [{ id: "10", name: "Q4 Continuous Review", status: "ACTIVE", total_users: 84 } as any],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });
    vi.spyOn(systemService, "getLifecycleActions" as any).mockResolvedValue({
      success: true,
      data: [{ id: "5", status: "PENDING_APPROVAL" }],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });

    renderWithProviders(<Index />);

    await waitFor(() => {
      expect(screen.queryByText("2,847")).not.toBeInTheDocument();
    });
    expect(screen.getByText("84")).toBeInTheDocument();
  });

  it("renders ReviewDetails Near-Real-Time Workbench with Orphan account badge, real target systems, and Strong-Gate queue", async () => {
    vi.spyOn(systemService, "getSystems").mockResolvedValue({
      success: true,
      data: [
        { id: "1", name: "Rippling HRIS", is_system_of_truth: true } as any,
        { id: "2", name: "GitHub Prod", is_system_of_truth: false } as any,
      ],
      pagination: { page: 1, limit: 10, total: 2, pages: 1 },
    });
    vi.spyOn(campaignService, "getCampaigns").mockResolvedValue({
      success: true,
      data: [
        {
          id: 77,
          name: "Near-Real-Time GitHub Review",
          status: "ACTIVE",
          total_users: 14,
          target_systems: [2],
        },
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });
    vi.spyOn(campaignService, "getSchedules").mockResolvedValue({
      success: true,
      data: [],
      pagination: { page: 1, limit: 10, total: 0, pages: 0 },
    });
    vi.spyOn(campaignService, "getRecommendations").mockResolvedValue({
      success: true,
      data: [
        {
          id: 501,
          campaign: 77,
          user: null,
          user_name: "[Orphan] ghost.contractor@external.example",
          user_email: "ghost.contractor@external.example",
          access_level: "Maintainer",
          ai_action: "REVOKE",
          ai_citation: "Deterministic: Human user not found in HRIS (Orphan Account).",
          matching_evidence: { system_name: "GitHub Prod" },
          status: "PENDING",
        },
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });
    vi.spyOn(campaignService, "getDeprovisioningQueue").mockResolvedValue({
      success: true,
      data: [
        {
          id: 88,
          recommendation: 501,
          user_name: "Shadow Contractor",
          user_email: "ghost.contractor@external.example",
          system_name: "GitHub Prod",
          status: "APPROVED",
          requested_at: "2026-11-13T00:00:00Z",
        },
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });

    renderWithProviders(<ReviewDetails />);

    await waitFor(() => {
      expect(screen.getByText("Near-Real-Time GitHub Review")).toBeInTheDocument();
      expect(screen.getByText("Orphan")).toBeInTheDocument();
    });
    expect(screen.queryByText("Office 365")).not.toBeInTheDocument();
    expect(screen.getAllByText("GitHub Prod").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Evidence Pack")).toBeInTheDocument();
    expect(screen.getByText("Execute Revocation")).toBeInTheDocument();
  });

  it("renders Salesforce Clone Profile, Zoom Assign Phone, Heymarket, Chili Piper, Claude.ai & GitLab cards", async () => {
    vi.spyOn(systemService, "getSystems").mockResolvedValue({
      success: true,
      data: [
        { id: "10", name: "Salesforce CRM", type: "SAAS", connector_type: "SALESFORCE", status: "ACTIVE" } as any,
        { id: "11", name: "Zoom Phone", type: "SAAS", connector_type: "ZOOM", status: "ACTIVE" } as any,
        { id: "12", name: "Heymarket SMS", type: "SAAS", connector_type: "HEYMARKET", status: "ACTIVE" } as any,
        { id: "13", name: "Chili Piper Fire", type: "SAAS", connector_type: "CHILIPIPER", status: "ACTIVE" } as any,
        { id: "14", name: "Claude.ai Enterprise", type: "SAAS", connector_type: "CLAUDE", status: "ACTIVE" } as any,
        { id: "15", name: "GitLab Group", type: "SAAS", connector_type: "GITLAB", status: "ACTIVE" } as any,
        { id: "16", name: "Google Workspace Corp", type: "SAAS", connector_type: "GOOGLE_WORKSPACE", status: "ACTIVE" } as any,
      ],
      pagination: { page: 1, limit: 10, total: 7, pages: 1 },
    });
    vi.spyOn(systemService, "getSystemTypes").mockResolvedValue({
      success: true,
      data: [
        ["SALESFORCE", "Salesforce"],
        ["ZOOM", "Zoom"],
        ["HEYMARKET", "Heymarket"],
        ["CHILIPIPER", "Chili Piper"],
        ["CLAUDE", "Claude.ai (Anthropic Admin)"],
        ["GITLAB", "GitLab"],
      ] as any,
    });
    vi.spyOn(systemService, "getLifecycleActions" as any).mockResolvedValue({
      success: true,
      data: [],
      pagination: { page: 1, limit: 10, total: 0, pages: 1 },
    });
    vi.spyOn(systemService, "getWorkspaceAliasSignatureState").mockResolvedValue({
      success: true,
      data: { signature_html_template: "", managed_aliases: [] },
    });

    renderWithProviders(<SystemConnectors />);

    await waitFor(() => {
      expect(screen.getByText("Claude.ai Enterprise")).toBeInTheDocument();
    });
    expect(screen.getByLabelText("Clone Profile on Salesforce CRM")).toBeInTheDocument();
    expect(screen.getByLabelText("Assign Zoom Phone on Zoom Phone")).toBeInTheDocument();
    const gwsBtn = screen.getByLabelText("Aliases and Signatures on Google Workspace Corp");
    expect(gwsBtn).toBeInTheDocument();
    expect(screen.getByText("Heymarket SMS")).toBeInTheDocument();
    expect(screen.getByText("Chili Piper Fire")).toBeInTheDocument();
    expect(screen.getByText("GitLab Group")).toBeInTheDocument();

    fireEvent.click(gwsBtn);
    await waitFor(() => {
      expect(screen.getByText("Custom Add Workspace Alias (Live)")).toBeInTheDocument();
      expect(screen.getByText("Add Custom Alias")).toBeInTheDocument();
    });
  });

  it("renders Disconnected Slack Evidence Verification Queue and Request Slack List action", async () => {
    vi.spyOn(systemService, "getSystems").mockResolvedValue({
      success: true,
      data: [
        {
          id: "22",
          name: "Legacy Billing App",
          type: "SAAS",
          connector_type: "DISCONNECTED",
          status: "ACTIVE",
        } as any,
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });
    vi.spyOn(systemService, "getSystemTypes").mockResolvedValue({
      success: true,
      data: [["DISCONNECTED", "Disconnected / Slack"]] as any,
    });
    vi.spyOn(systemService, "getLifecycleActions" as any).mockResolvedValue({
      success: true,
      data: [],
      pagination: { page: 1, limit: 10, total: 0, pages: 1 },
    });
    vi.spyOn(systemService, "getVerifications").mockResolvedValue({
      success: true,
      data: [
        {
          id: 301,
          system_name: "Legacy Billing App",
          extracted_data: [{ email: "fin@steekasecurity.test", role: "Billing Admin" }],
          metadata: { is_stale: true },
          status: "PENDING",
          created_at: "2026-11-19T12:00:00Z",
        },
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });

    renderWithProviders(<SystemConnectors />);

    await waitFor(() => {
      expect(screen.getByText(/Pending Slack Evidence Verifications/i)).toBeInTheDocument();
      expect(screen.getByText(/Stale Screenshot Date/i)).toBeInTheDocument();
      expect(screen.getByText(/Approve & Import/i)).toBeInTheDocument();
      expect(screen.getByText(/Request Slack List/i)).toBeInTheDocument();
      expect(screen.getByLabelText("Upload Roster for Legacy Billing App")).toBeInTheDocument();
    });
  });

  it("supports creating a Disconnected App with a Slack Owner inside Connector Studio and hides Admin-only buttons for Analysts", async () => {
    vi.spyOn(systemService, "getSystems").mockResolvedValue({
      success: true,
      data: [
        {
          id: "22",
          name: "Legacy Billing App",
          type: "SAAS",
          connector_type: "DISCONNECTED",
          system_owner_email: "owner@steekasecurity.demo",
          status: "ACTIVE",
        } as any,
      ],
      pagination: { page: 1, limit: 10, total: 1, pages: 1 },
    });
    vi.spyOn(systemService, "getSystemTypes").mockResolvedValue({
      success: true,
      data: [["DISCONNECTED", "Disconnected / Slack"]] as any,
    });
    vi.spyOn(systemService, "getLifecycleActions" as any).mockResolvedValue({
      success: true,
      data: [],
      pagination: { page: 1, limit: 10, total: 0, pages: 1 },
    });
    const createSpy = vi.spyOn(systemService, "createSystem").mockResolvedValue({
      success: true,
      data: { id: 909, name: "Figma Disconnected", connector_type: "DISCONNECTED" } as any,
    });

    const { unmount } = renderWithProviders(<SystemConnectors />);
    await waitFor(() => {
      expect(screen.getByText("Connector Studio")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("Connector Studio"));
    await waitFor(() => {
      expect(screen.getByText(/Disconnected App \(Slack Owner\)/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Disconnected App \(Slack Owner\)/i));
    fireEvent.change(screen.getByLabelText("Application Name"), {
      target: { value: "Figma Disconnected" },
    });
    fireEvent.change(screen.getByLabelText(/App Owner Email/i), {
      target: { value: "figma.owner@steekasecurity.demo" },
    });
    fireEvent.click(screen.getByText("Create Disconnected App"));
    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "Figma Disconnected",
          connector_type: "DISCONNECTED",
          system_owner_email: "figma.owner@steekasecurity.demo",
        })
      );
    });
    unmount();

    // Now render as ANALYST and verify Admin-only Connector Studio / Add System / Delete buttons are hidden
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <PermissionProvider userRole={"ANALYST" as any} permissions={[]}>
          <MemoryRouter>
            <SystemConnectors />
          </MemoryRouter>
        </PermissionProvider>
      </QueryClientProvider>
    );
    await waitFor(() => {
      expect(screen.getByText("Legacy Billing App")).toBeInTheDocument();
    });
    expect(screen.queryByText("Connector Studio")).not.toBeInTheDocument();
    expect(screen.queryByText("Add System")).not.toBeInTheDocument();
    expect(screen.getByText("Request Slack List")).toBeInTheDocument();
    expect(screen.getByLabelText("Upload Roster for Legacy Billing App")).toBeInTheDocument();
  });
});
