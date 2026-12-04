import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  MessageSquare,
  Network,
  Play,
  Send,
  Shield,
  ShieldAlert,
  Sparkles,
  Users,
  Zap,
} from "lucide-react";

import { Layout } from "@/components/Layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { usePermission } from "@/contexts/PermissionContext";
import { useAuth } from "@/hooks/useAuth";
import { useCampaignsApi } from "@/hooks/useCampaignsApi";
import { auditService } from "@/services/auditService";
import { campaignService, CopilotResponse } from "@/services/campaignService";
import { systemService } from "@/services/systemService";

const QUICK_PROMPTS = [
  "Which terminated or orphan users still have active access?",
  "Summarize privileged admin accounts needing review",
  "Show active onboarding and offboarding policy coverage",
];

const Index = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const canManageSystems = usePermission("system.manage");
  const canManageUsers = usePermission("users.manage");
  const { useStartReviewNow } = useCampaignsApi();
  const startReviewMutation = useStartReviewNow();

  const [copilotQuery, setCopilotQuery] = useState("");
  const [copilotAnswer, setCopilotAnswer] = useState<CopilotResponse | null>(null);

  const { data: systemsResp } = useQuery({
    queryKey: ["systems", undefined],
    queryFn: () => systemService.getSystems(),
  });
  const { data: campaignsResp } = useQuery({
    queryKey: ["campaigns", undefined],
    queryFn: () => campaignService.getCampaigns(),
  });
  const { data: lifecycleResp } = useQuery({
    queryKey: ["lifecycle-actions"],
    queryFn: () => systemService.getLifecycleActions(),
  });
  const { data: deprovResp } = useQuery({
    queryKey: ["deprovisioning"],
    queryFn: () => campaignService.getDeprovisioningQueue(),
  });
  const { data: verifResp } = useQuery({
    queryKey: ["slack-verifications"],
    queryFn: () => systemService.getVerifications(),
  });
  const { data: driftResp } = useQuery({
    queryKey: ["drift-alerts"],
    queryFn: () => auditService.getDriftAlerts(),
  });

  const copilotMut = useMutation({
    mutationFn: (q: string) => campaignService.askCopilot(q),
    onSuccess: (resp) => {
      if (resp.data) setCopilotAnswer(resp.data);
    },
  });

  const systems: any[] = systemsResp?.data || [];
  const campaigns: any[] = campaignsResp?.data || [];
  const lifecycleActions: any[] = lifecycleResp?.data || [];
  const deprovQueue: any[] = deprovResp?.data || [];
  const verifications: any[] = verifResp?.data || [];
  const driftAlerts: any[] = driftResp?.data || [];

  const totalUsersReviewed = campaigns.reduce(
    (sum, c) => sum + Number(c.total_users ?? c.totalUsers ?? 0),
    0
  );
  const activeCampaignsCount = campaigns.filter(
    (c) => String(c.status || "").toUpperCase() === "ACTIVE" || c.status === "running"
  ).length;
  const pendingJmlCount = lifecycleActions.filter((a) =>
    ["PENDING_APPROVAL", "PLANNED_DRY_RUN", "DRY_RUN_PLANNED", "APPROVED"].includes(a.status)
  ).length;
  const openGateCount = deprovQueue.filter((d) =>
    ["PENDING", "LOCKED_BY_GUARDRAIL", "APPROVED"].includes(d.status)
  ).length;
  const openDriftCount = driftAlerts.filter(
    (d) => String(d.status || "OPEN").toUpperCase() !== "RESOLVED"
  ).length;

  const targetSystemIds = systems
    .filter((s) => !(s.is_system_of_truth ?? s.isSystemOfTruth))
    .map((s) => s.id);

  const handleQuickStartReview = (scope: "ALL_ACCESS" | "PRIVILEGED_ONLY") => {
    if (targetSystemIds.length === 0) {
      navigate("/connectors");
      return;
    }
    const label =
      scope === "PRIVILEGED_ONLY"
        ? `Privileged Admin Review (${new Date().toLocaleDateString()})`
        : `Full Access Review (${new Date().toLocaleDateString()})`;
    startReviewMutation.mutate(
      {
        name: label,
        system_ids: targetSystemIds,
        review_scope: scope,
      },
      {
        onSuccess: () => navigate("/campaigns"),
      }
    );
  };

  const submitCopilot = (q?: string) => {
    const finalQuery = (q ?? copilotQuery).trim();
    if (!finalQuery) return;
    setCopilotQuery(finalQuery);
    copilotMut.mutate(finalQuery);
  };

  return (
    <Layout>
      <div className="min-h-full bg-slate-50">
        <div className="max-w-7xl mx-auto px-6 py-8 space-y-8">
          <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-6">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-enterprise-teal">
                <Shield className="w-4 h-4" />
                <span>Self-Service Access Governance Command Center</span>
              </div>
              <h1 className="text-2xl md:text-3xl font-bold text-slate-900">
                Welcome back{user?.name ? `, ${user.name}` : ""}
              </h1>
              <p className="text-sm text-slate-600 max-w-2xl">
                Triage active access reviews, approve Joiner and Leaver automations, onboard API or Slack-reviewed disconnected apps, and verify immutable audit packs without asking employees to fill out spreadsheets.
              </p>
            </div>
            <div className="flex flex-wrap gap-2.5 shrink-0">
              <Button
                onClick={() => handleQuickStartReview("PRIVILEGED_ONLY")}
                disabled={startReviewMutation.isPending}
                className="bg-enterprise-teal hover:bg-enterprise-teal/90"
              >
                <Play className="w-4 h-4 mr-1.5" />
                Run Privileged Review
              </Button>
              <Button
                variant="outline"
                onClick={() => handleQuickStartReview("ALL_ACCESS")}
                disabled={startReviewMutation.isPending}
              >
                <Shield className="w-4 h-4 mr-1.5" />
                Run Full Review
              </Button>
              <Button variant="outline" asChild>
                <Link to="/connectors">
                  <Zap className="w-4 h-4 mr-1.5 text-enterprise-teal" />
                  Connector Studio
                </Link>
              </Button>
              {canManageUsers && (
                <Button variant="outline" asChild>
                  <Link to="/users">
                    <Users className="w-4 h-4 mr-1.5" />
                    Manage Team
                  </Link>
                </Button>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
            <Link
              to="/connectors"
              className="bg-white border border-slate-200 rounded-xl p-4 hover:border-enterprise-teal transition-colors"
            >
              <div className="text-xs font-medium text-slate-500">Connected Systems</div>
              <div className="text-2xl font-bold text-slate-900 mt-1">{systems.length}</div>
              <div className="text-xs text-enterprise-teal mt-1 inline-flex items-center gap-1">
                Manage apps <ArrowRight className="w-3 h-3" />
              </div>
            </Link>

            <Link
              to="/campaigns"
              className="bg-white border border-slate-200 rounded-xl p-4 hover:border-enterprise-teal transition-colors"
            >
              <div className="text-xs font-medium text-slate-500">Identities Reviewed</div>
              <div className="text-2xl font-bold text-emerald-700 mt-1">{totalUsersReviewed}</div>
              <div className="text-xs text-slate-500 mt-1">{activeCampaignsCount} active campaigns</div>
            </Link>

            <Link
              to="/campaigns?tab=gate"
              className="bg-white border border-slate-200 rounded-xl p-4 hover:border-enterprise-teal transition-colors"
            >
              <div className="text-xs font-medium text-slate-500">Strong-Gate Queue</div>
              <div className="text-2xl font-bold text-red-700 mt-1">{openGateCount}</div>
              <div className="text-xs text-slate-500 mt-1">Pending revocations</div>
            </Link>

            <Link
              to="/connectors#jml-queue"
              className="bg-white border border-slate-200 rounded-xl p-4 hover:border-enterprise-teal transition-colors"
            >
              <div className="text-xs font-medium text-slate-500">Staged JML Actions</div>
              <div className="text-2xl font-bold text-amber-700 mt-1">{pendingJmlCount}</div>
              <div className="text-xs text-slate-500 mt-1">Joiner / Leaver queue</div>
            </Link>

            <Link
              to="/connectors#slack-queue"
              className="bg-white border border-slate-200 rounded-xl p-4 hover:border-enterprise-teal transition-colors"
            >
              <div className="text-xs font-medium text-slate-500">Slack App Evidence</div>
              <div className="text-2xl font-bold text-indigo-700 mt-1">{verifications.length}</div>
              <div className="text-xs text-slate-500 mt-1">Disconnected rosters</div>
            </Link>

            <Link
              to="/audit"
              className="bg-white border border-slate-200 rounded-xl p-4 hover:border-enterprise-teal transition-colors"
            >
              <div className="text-xs font-medium text-slate-500">Open Drift Alerts</div>
              <div className="text-2xl font-bold text-purple-700 mt-1">{openDriftCount}</div>
              <div className="text-xs text-slate-500 mt-1">Verify audit ledger</div>
            </Link>
          </div>

          <div className="grid lg:grid-cols-3 gap-6">
            <Card className="lg:col-span-2 border-slate-200">
              <CardHeader className="pb-3">
                <CardTitle className="text-lg flex items-center gap-2">
                  <Sparkles className="w-5 h-5 text-enterprise-teal" />
                  <span>Ask Ohlad Governance Copilot</span>
                </CardTitle>
                <CardDescription>
                  Query live cross-system access findings, terminated accounts, and policy coverage in plain English.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    submitCopilot();
                  }}
                  className="flex gap-2"
                >
                  <Input
                    aria-label="Ask Governance Copilot"
                    placeholder="Ask about orphan accounts, privileged admins, or offboarding status..."
                    value={copilotQuery}
                    onChange={(e) => setCopilotQuery(e.target.value)}
                  />
                  <Button
                    type="submit"
                    disabled={!copilotQuery.trim() || copilotMut.isPending}
                    className="bg-enterprise-teal hover:bg-enterprise-teal/90 shrink-0"
                  >
                    <Send className="w-4 h-4 mr-1.5" />
                    {copilotMut.isPending ? "Analyzing..." : "Ask"}
                  </Button>
                </form>

                <div className="flex flex-wrap gap-2">
                  {QUICK_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => submitCopilot(prompt)}
                      className="text-xs px-3 py-1.5 rounded-full bg-slate-100 text-slate-700 hover:bg-slate-200 transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>

                {copilotAnswer && (
                  <div className="bg-slate-900 text-slate-100 rounded-lg p-4 space-y-2 text-sm">
                    <div className="font-medium text-emerald-300 whitespace-pre-line">
                      {copilotAnswer.answer || copilotAnswer.summary}
                    </div>
                    {Array.isArray(copilotAnswer.results) && copilotAnswer.results.length > 0 && (
                      <div className="space-y-1.5 pt-2 border-t border-slate-700 text-xs">
                        {copilotAnswer.results.slice(0, 5).map((item, idx) => (
                          <div key={idx} className="flex flex-wrap justify-between gap-2 text-slate-300">
                            <span className="font-mono">
                              {item.email || item.name || item.system || JSON.stringify(item)}
                            </span>
                            {item.detail && <span className="text-slate-400">{item.detail}</span>}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="border-slate-200">
              <CardHeader className="pb-3">
                <CardTitle className="text-lg">Self-Service Workflows</CardTitle>
                <CardDescription>
                  Role-tailored shortcuts for {canManageSystems ? "Administrators" : "Security Analysts"}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5 text-sm">
                <Link
                  to="/campaigns"
                  className="flex items-center justify-between p-3 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <div className="flex items-center gap-2.5">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span className="font-medium text-slate-800">Triage Access Review Findings</span>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
                <Link
                  to="/campaigns?tab=gate"
                  className="flex items-center justify-between p-3 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <div className="flex items-center gap-2.5">
                    <ShieldAlert className="w-4 h-4 text-red-600" />
                    <span className="font-medium text-slate-800">Strong-Gate Revocation Queue</span>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
                <Link
                  to="/connectors"
                  className="flex items-center justify-between p-3 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <div className="flex items-center gap-2.5">
                    <MessageSquare className="w-4 h-4 text-indigo-600" />
                    <span className="font-medium text-slate-800">
                      Disconnected Apps & Slack Owners
                    </span>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
                <Link
                  to="/settings"
                  className="flex items-center justify-between p-3 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <div className="flex items-center gap-2.5">
                    <Network className="w-4 h-4 text-enterprise-teal" />
                    <span className="font-medium text-slate-800">
                      {canManageSystems ? "Configure JML Policies & Webhooks" : "Inspect JML Policies & Webhooks"}
                    </span>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
                <Link
                  to="/audit"
                  className="flex items-center justify-between p-3 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <div className="flex items-center gap-2.5">
                    <AlertTriangle className="w-4 h-4 text-amber-600" />
                    <span className="font-medium text-slate-800">Download SOC2 Evidence ZIPs</span>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </Layout>
  );
};

export default Index;
