import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  Lock,
  Pause,
  Play,
  RefreshCw,
  ShieldAlert,
  Trash2,
  XCircle,
  Zap,
} from "lucide-react";

import { CampaignScheduleDraft, CampaignScheduler } from "@/components/CampaignScheduler";
import { Layout } from "@/components/Layout";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { usePermission, useRole } from "@/contexts/PermissionContext";
import { useToast } from "@/hooks/use-toast";
import { useCampaignsApi } from "@/hooks/useCampaignsApi";
import { useSystemsApi } from "@/hooks/useSystemsApi";
import { campaignService } from "@/services/campaignService";

const ReviewDetails = () => {
  const { toast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const canManageSystems = usePermission("system.manage");
  const canExecuteStrongGate = useRole(["global_admin", "analyst"]);

  const initialFocus = searchParams.get("tab") === "gate" ? "GATE" : "ALL";
  const [focusView, setFocusView] = useState<"ALL" | "FINDINGS" | "GATE" | "LAUNCH">(initialFocus);

  useEffect(() => {
    if (searchParams.get("tab") === "gate") {
      setFocusView("GATE");
    }
  }, [searchParams]);

  const [campaignName, setCampaignName] = useState("");
  const [reviewScope, setReviewScope] = useState<"ALL_ACCESS" | "PRIVILEGED_ONLY">("ALL_ACCESS");
  const [findingFilter, setFindingFilter] = useState<string>("ALL");
  const [systemFilter, setSystemFilter] = useState<string>("ALL");
  const [findingSearch, setFindingSearch] = useState("");
  const [exceptionTargetRec, setExceptionTargetRec] = useState<any | null>(null);
  const [exceptionExpiryDate, setExceptionExpiryDate] = useState("");
  const [scheduleDraft, setScheduleDraft] = useState<CampaignScheduleDraft>({
    frequency: "QUARTERLY",
    systemIds: [],
    startDate: "",
    startTime: "09:00",
  });
  const [selectedCampaignId, setSelectedCampaignId] = useState<string | number | null>(null);

  const {
    useGetCampaigns,
    useStartReviewNow,
    useCompleteCampaign,
    useDeleteCampaign,
    useGetRecommendations,
    useApproveRecommendation,
    useRejectRecommendation,
    useRevokeRecommendation,
    useDowngradeRecommendation,
    useBatchApproveVerified,
    useGetDeprovisioningQueue,
    useApproveDeprovisioning,
    useExecuteDeprovisioning,
    useRejectDeprovisioning,
    useGetSchedules,
    useCreateSchedule,
    useUpdateSchedule,
    useDeleteSchedule,
  } = useCampaignsApi();
  const { useGetSystems } = useSystemsApi();

  const { data: campaignsResponse, isLoading: campaignsLoading } = useGetCampaigns();
  const { data: systemsResponse } = useGetSystems();
  const { data: schedulesResponse } = useGetSchedules();
  const { data: deprovResponse } = useGetDeprovisioningQueue();

  const campaigns = campaignsResponse?.data || [];
  const systems = systemsResponse?.data || [];
  const schedules = schedulesResponse?.data || [];
  const deprovisioningQueue = deprovResponse?.data || [];

  const effectiveCampaignId = selectedCampaignId ?? campaigns[0]?.id ?? null;

  const { data: recommendationsResponse, isLoading: recsLoading } =
    useGetRecommendations(effectiveCampaignId);
  const recommendations = recommendationsResponse?.data || [];

  const startReviewMutation = useStartReviewNow();
  const completeCampaignMutation = useCompleteCampaign();
  const deleteCampaignMutation = useDeleteCampaign();
  const approveRecMutation = useApproveRecommendation();
  const rejectRecMutation = useRejectRecommendation();
  const revokeRecMutation = useRevokeRecommendation();
  const downgradeRecMutation = useDowngradeRecommendation();
  const batchApproveMutation = useBatchApproveVerified();
  const approveDeprovMutation = useApproveDeprovisioning();
  const executeDeprovMutation = useExecuteDeprovisioning();
  const rejectDeprovMutation = useRejectDeprovisioning();
  const createScheduleMutation = useCreateSchedule();
  const updateScheduleMutation = useUpdateSchedule();
  const deleteScheduleMutation = useDeleteSchedule();

  const getSystemNames = (systemIds: Array<string | number> = []) =>
    systemIds.map((id) => {
      const match = systems.find((s: any) => String(s.id) === String(id));
      return match ? match.name : `System #${id}`;
    });

  const handleLaunchImmediateReview = () => {
    if (!campaignName.trim() || scheduleDraft.systemIds.length === 0) return;
    startReviewMutation.mutate(
      {
        name: campaignName.trim(),
        system_ids: scheduleDraft.systemIds,
        review_scope: reviewScope,
      },
      {
        onSuccess: (resp) => {
          setCampaignName("");
          if (resp.data?.id) {
            setSelectedCampaignId(resp.data.id);
          }
        },
      }
    );
  };

  const handleSaveRecurringSchedule = () => {
    if (!campaignName.trim() || scheduleDraft.systemIds.length === 0 || !scheduleDraft.frequency) {
      return;
    }
    const nextRunIso = scheduleDraft.startDate
      ? new Date(`${scheduleDraft.startDate}T${scheduleDraft.startTime || "09:00"}:00`).toISOString()
      : new Date().toISOString();

    createScheduleMutation.mutate(
      {
        name: campaignName.trim(),
        frequency: scheduleDraft.frequency,
        review_scope: reviewScope,
        target_systems: scheduleDraft.systemIds,
        next_run: nextRunIso,
        is_active: true,
      },
      {
        onSuccess: () => setCampaignName(""),
      }
    );
  };

  const handleDownloadPack = async (campaignId: string | number) => {
    try {
      await campaignService.downloadEvidencePack(campaignId);
      toast({
        title: "SOC2 Evidence Pack Downloaded",
        description: "Cryptographic PDF certification and raw CSV exported.",
      });
    } catch (err: any) {
      toast({
        title: "Download Failed",
        description: err?.message || "Unable to export evidence pack.",
        variant: "destructive",
      });
    }
  };

  const handleConfirmExceptionApproval = () => {
    if (!exceptionTargetRec || !exceptionExpiryDate) return;
    approveRecMutation.mutate(
      {
        id: exceptionTargetRec.id,
        expiresAt: new Date(`${exceptionExpiryDate}T23:59:59`).toISOString(),
      },
      {
        onSuccess: () => {
          setExceptionTargetRec(null);
          setExceptionExpiryDate("");
        },
      }
    );
  };

  const activeCampaign = campaigns.find((c) => String(c.id) === String(effectiveCampaignId));
  const orphanCount = recommendations.filter((r) => !r.user).length;
  const privilegedCount = recommendations.filter((r) => Boolean(r.is_privileged)).length;
  const revokeCount = recommendations.filter(
    (r) =>
      r.ai_action === "REVOKE" &&
      !["APPROVED_MANUAL", "REJECTED", "DEPROVISIONED"].includes(r.status)
  ).length;
  const pendingCount = recommendations.filter((r) => r.status === "PENDING").length;
  const openGateItemsCount = deprovisioningQueue.filter((i) =>
    ["PENDING", "LOCKED_BY_GUARDRAIL", "APPROVED"].includes(i.status)
  ).length;

  const distinctRecSystems = Array.from(
    new Set(
      recommendations
        .map((r) => (r as any).system_name || r.matching_evidence?.system_name)
        .filter(Boolean)
    )
  ) as string[];

  const visibleRecommendations = recommendations.filter((r) => {
    const recSys = (r as any).system_name || r.matching_evidence?.system_name || "Target System";
    if (systemFilter !== "ALL" && recSys !== systemFilter) return false;
    if (findingFilter === "PRIVILEGED" && !r.is_privileged) return false;
    if (findingFilter === "REVOKE" && r.ai_action !== "REVOKE") return false;
    if (findingFilter === "DOWNGRADE" && r.ai_action !== "DOWNGRADE") return false;
    if (findingFilter === "ORPHAN" && r.user) return false;
    if (findingFilter === "PENDING" && r.status !== "PENDING") return false;
    const q = findingSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      String(r.user_name || "").toLowerCase().includes(q) ||
      String(r.user_email || "").toLowerCase().includes(q) ||
      String(r.access_level || "").toLowerCase().includes(q) ||
      String(r.ai_citation || "").toLowerCase().includes(q)
    );
  });

  if (campaignsLoading) {
    return (
      <Layout>
        <div className="flex justify-center items-center h-64">
          <RefreshCw className="w-8 h-8 animate-spin text-enterprise-teal" />
        </div>
      </Layout>
    );
  }

  const switchFocus = (view: "ALL" | "FINDINGS" | "GATE" | "LAUNCH") => {
    setFocusView(view);
    if (view === "GATE") {
      setSearchParams({ tab: "gate" });
    } else {
      setSearchParams({});
    }
  };

  return (
    <Layout>
      <div className="min-h-full bg-slate-50">
        <div className="max-w-7xl mx-auto px-6 py-8 space-y-8">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-3xl font-bold text-slate-900 mb-1">
                Near-Real-Time Access Reviews & Remediation
              </h1>
              <p className="text-slate-600 text-sm">
                Diff live cloud, SaaS, and Slack-reviewed rosters against your HRIS Source of Truth, triage exceptions, and execute Strong-Gate revocations.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5 bg-white border border-slate-200 rounded-lg p-1">
              <button
                type="button"
                onClick={() => switchFocus("ALL")}
                className={`px-3 py-1.5 rounded text-xs font-semibold transition-colors ${
                  focusView === "ALL"
                    ? "bg-enterprise-teal text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Full Workbench
              </button>
              <button
                type="button"
                onClick={() => switchFocus("FINDINGS")}
                className={`px-3 py-1.5 rounded text-xs font-semibold transition-colors ${
                  focusView === "FINDINGS"
                    ? "bg-enterprise-teal text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Findings ({pendingCount} Pending)
              </button>
              <button
                type="button"
                onClick={() => switchFocus("GATE")}
                className={`px-3 py-1.5 rounded text-xs font-semibold transition-colors ${
                  focusView === "GATE"
                    ? "bg-enterprise-teal text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Strong-Gate Queue ({openGateItemsCount})
              </button>
              <button
                type="button"
                onClick={() => switchFocus("LAUNCH")}
                className={`px-3 py-1.5 rounded text-xs font-semibold transition-colors ${
                  focusView === "LAUNCH"
                    ? "bg-enterprise-teal text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Launch & Schedules ({schedules.length})
              </button>
            </div>
          </div>

          <Dialog
            open={!!exceptionTargetRec}
            onOpenChange={(open) => !open && setExceptionTargetRec(null)}
          >
            <DialogContent className="max-w-md">
              <DialogHeader>
                <DialogTitle>Grant Time-Bound Access Exception</DialogTitle>
                <DialogDescription>
                  Approve temporary access for{" "}
                  <strong>{exceptionTargetRec?.user_email}</strong> with an automatic expiry date. Once expired, Ohlad flags the entitlement for revocation again.
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-4">
                <div>
                  <Label htmlFor="exception-expiry-input">Exception Expiry Date</Label>
                  <Input
                    id="exception-expiry-input"
                    type="date"
                    value={exceptionExpiryDate}
                    onChange={(e) => setExceptionExpiryDate(e.target.value)}
                  />
                </div>
                <Button
                  type="button"
                  onClick={handleConfirmExceptionApproval}
                  disabled={!exceptionExpiryDate || approveRecMutation.isPending}
                  className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
                >
                  Confirm Time-Bound Exception
                </Button>
              </div>
            </DialogContent>
          </Dialog>

          {(focusView === "ALL" || focusView === "LAUNCH") && (
            <div className="grid lg:grid-cols-2 gap-8">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center space-x-2">
                    <Zap className="w-5 h-5 text-enterprise-teal" />
                    <span>Launch or Schedule Access Review</span>
                  </CardTitle>
                  <CardDescription>
                    Run an immediate live diff now or register an automated recurring schedule.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div>
                    <Label htmlFor="campaign-name">Campaign Name</Label>
                    <Input
                      id="campaign-name"
                      placeholder="e.g., Q4 Production GitHub & AWS Review"
                      value={campaignName}
                      onChange={(e) => setCampaignName(e.target.value)}
                    />
                  </div>

                  <div>
                    <Label htmlFor="review-scope">Review Scope</Label>
                    <select
                      id="review-scope"
                      value={reviewScope}
                      onChange={(e) =>
                        setReviewScope(e.target.value as "ALL_ACCESS" | "PRIVILEGED_ONLY")
                      }
                      className="w-full h-10 mt-1 rounded-md border border-input bg-white px-3 text-sm"
                    >
                      <option value="ALL_ACCESS">
                        Full Access Review (All Users & Contractors)
                      </option>
                      <option value="PRIVILEGED_ONLY">
                        Privileged Access Review (Admins, Owners & Service Accounts Only)
                      </option>
                    </select>
                  </div>

                  <div className="flex flex-col sm:flex-row gap-3 pt-2">
                    <Button
                      onClick={handleLaunchImmediateReview}
                      className="flex-1 bg-enterprise-teal hover:bg-enterprise-teal/90"
                      disabled={
                        !campaignName.trim() ||
                        scheduleDraft.systemIds.length === 0 ||
                        startReviewMutation.isPending
                      }
                    >
                      <Play className="w-4 h-4 mr-2" />
                      {startReviewMutation.isPending
                        ? "Syncing & Evaluating..."
                        : "Run Near-Real-Time Review Now"}
                    </Button>
                    <Button
                      variant="outline"
                      onClick={handleSaveRecurringSchedule}
                      disabled={
                        !campaignName.trim() ||
                        scheduleDraft.systemIds.length === 0 ||
                        !scheduleDraft.frequency ||
                        createScheduleMutation.isPending
                      }
                    >
                      <Calendar className="w-4 h-4 mr-2" />
                      Save Recurring Schedule
                    </Button>
                  </div>

                  {schedules.length > 0 && (
                    <div className="pt-4 border-t border-slate-100 space-y-2">
                      <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        Recurring Review Schedules ({schedules.length})
                      </div>
                      {schedules.map((sched) => (
                        <div
                          key={String(sched.id)}
                          className="flex flex-wrap items-center justify-between gap-2 text-sm bg-slate-50 border border-slate-200 px-3 py-2 rounded-md"
                        >
                          <div className="space-y-0.5">
                            <div className="flex items-center gap-2">
                              <span className="font-medium text-slate-900">{sched.name}</span>
                              <span className="text-xs px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-700">
                                {sched.frequency}
                              </span>
                              {sched.review_scope === "PRIVILEGED_ONLY" && (
                                <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-amber-100 text-amber-900">
                                  Privileged Only
                                </span>
                              )}
                              <StatusBadge status={sched.is_active ? "ACTIVE" : "INACTIVE"} />
                            </div>
                            <div className="text-xs text-slate-500">
                              Next run: {sched.next_run ? new Date(sched.next_run).toLocaleString() : "Scheduled"}
                            </div>
                          </div>
                          <div className="flex items-center gap-1">
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={
                                sched.is_active
                                  ? `Pause schedule ${sched.name}`
                                  : `Resume schedule ${sched.name}`
                              }
                              onClick={() =>
                                updateScheduleMutation.mutate({
                                  id: sched.id,
                                  data: { is_active: !sched.is_active },
                                })
                              }
                            >
                              {sched.is_active ? (
                                <Pause className="w-3.5 h-3.5 text-slate-600" />
                              ) : (
                                <Play className="w-3.5 h-3.5 text-emerald-600" />
                              )}
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={`Delete schedule ${sched.name}`}
                              onClick={() => deleteScheduleMutation.mutate(sched.id)}
                            >
                              <Trash2 className="w-3.5 h-3.5 text-red-600" />
                            </Button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>

              <CampaignScheduler systems={systems as any} onScheduleChange={setScheduleDraft} />
            </div>
          )}

          {(focusView === "ALL" || focusView === "FINDINGS") && (
            <>
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center space-x-2">
                    <Calendar className="w-5 h-5" />
                    <span>Review Campaigns</span>
                  </CardTitle>
                  <CardDescription>
                    Inspect findings, complete campaigns to trigger ITSM/SIEM webhooks, or export signed SOC2 evidence packs.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {campaigns.length === 0 ? (
                    <p className="text-sm text-slate-500 py-6 text-center">
                      No review campaigns executed yet. Select target systems above and click &ldquo;Run Near-Real-Time Review Now&rdquo;.
                    </p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full">
                        <thead>
                          <tr className="border-b border-slate-200 text-sm">
                            <th className="text-left py-3 px-4 font-semibold text-slate-900">Campaign</th>
                            <th className="text-left py-3 px-4 font-semibold text-slate-900">Status</th>
                            <th className="text-left py-3 px-4 font-semibold text-slate-900">Systems</th>
                            <th className="text-left py-3 px-4 font-semibold text-slate-900">Evaluated Users</th>
                            <th className="text-left py-3 px-4 font-semibold text-slate-900">Actions</th>
                          </tr>
                        </thead>
                        <tbody>
                          {campaigns.map((campaign) => {
                            const isSelected = String(campaign.id) === String(effectiveCampaignId);
                            return (
                              <tr
                                key={String(campaign.id)}
                                className={`border-b border-slate-100 hover:bg-slate-50 ${
                                  isSelected ? "bg-red-50/40" : ""
                                }`}
                              >
                                <td className="py-3 px-4">
                                  <div className="font-medium text-slate-900 flex items-center gap-2 flex-wrap">
                                    <span>{campaign.name}</span>
                                    {campaign.review_scope === "PRIVILEGED_ONLY" ? (
                                      <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-amber-100 text-amber-900">
                                        Privileged Only
                                      </span>
                                    ) : (
                                      <span className="text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                                        All Access
                                      </span>
                                    )}
                                  </div>
                                  {campaign.created_at && (
                                    <div className="text-xs text-slate-500">
                                      Started {new Date(campaign.created_at).toLocaleString()}
                                    </div>
                                  )}
                                </td>
                                <td className="py-3 px-4">
                                  <StatusBadge status={campaign.status} />
                                </td>
                                <td className="py-3 px-4">
                                  <div className="flex flex-wrap gap-1">
                                    {getSystemNames(campaign.target_systems || []).map((name, idx) => (
                                      <span
                                        key={idx}
                                        className="px-2 py-0.5 bg-slate-100 text-slate-700 text-xs rounded-full"
                                      >
                                        {name}
                                      </span>
                                    ))}
                                  </div>
                                </td>
                                <td className="py-3 px-4 text-sm font-medium text-slate-900">
                                  {campaign.total_users ?? 0}
                                </td>
                                <td className="py-3 px-4">
                                  <div className="flex flex-wrap gap-2">
                                    <Button
                                      variant={isSelected ? "default" : "outline"}
                                      size="sm"
                                      onClick={() => setSelectedCampaignId(campaign.id)}
                                    >
                                      <Eye className="w-3.5 h-3.5 mr-1" />
                                      Findings
                                    </Button>
                                    {campaign.status !== "COMPLETED" && (
                                      <Button
                                        variant="outline"
                                        size="sm"
                                        onClick={() => completeCampaignMutation.mutate(campaign.id)}
                                        disabled={completeCampaignMutation.isPending}
                                      >
                                        <CheckCircle2 className="w-3.5 h-3.5 mr-1 text-emerald-600" />
                                        Complete
                                      </Button>
                                    )}
                                    <Button
                                      variant="outline"
                                      size="sm"
                                      onClick={() => handleDownloadPack(campaign.id)}
                                    >
                                      <Download className="w-3.5 h-3.5 mr-1" />
                                      Evidence Pack
                                    </Button>
                                    {canManageSystems && (
                                      <Button
                                        variant="outline"
                                        size="sm"
                                        aria-label={`Delete campaign ${campaign.name}`}
                                        className="text-red-600 hover:text-red-700"
                                        onClick={() => {
                                          if (window.confirm(`Delete campaign '${campaign.name}'?`)) {
                                            deleteCampaignMutation.mutate(campaign.id);
                                          }
                                        }}
                                      >
                                        <Trash2 className="w-3.5 h-3.5" />
                                      </Button>
                                    )}
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>

              {effectiveCampaignId && (
                <Card>
                  <CardHeader className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
                    <div>
                      <CardTitle>
                        Findings Workbench{activeCampaign ? `: ${activeCampaign.name}` : ""}
                      </CardTitle>
                      <CardDescription>
                        Total: {recommendations.length} | Privileged: {privilegedCount} | Open Revokes:{" "}
                        {revokeCount} | Orphans: {orphanCount} | Pending: {pendingCount}
                      </CardDescription>
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => batchApproveMutation.mutate(effectiveCampaignId)}
                      disabled={batchApproveMutation.isPending || pendingCount === 0}
                    >
                      <CheckCircle2 className="w-4 h-4 mr-1.5 text-emerald-600" />
                      Approve Standard Verified Users
                    </Button>
                  </CardHeader>
                  <CardContent>
                    <div className="flex flex-wrap items-center justify-between gap-3 mb-4 pb-3 border-b border-slate-100">
                      <div className="flex flex-wrap gap-1.5">
                        {["ALL", "PRIVILEGED", "REVOKE", "DOWNGRADE", "ORPHAN", "PENDING"].map((f) => (
                          <button
                            key={f}
                            type="button"
                            onClick={() => setFindingFilter(f)}
                            className={`px-2.5 py-1 rounded text-xs font-medium ${
                              findingFilter === f
                                ? "bg-enterprise-teal text-white"
                                : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                            }`}
                          >
                            {f}
                          </button>
                        ))}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {distinctRecSystems.length > 1 && (
                          <select
                            aria-label="Filter findings by system"
                            value={systemFilter}
                            onChange={(e) => setSystemFilter(e.target.value)}
                            className="h-8 rounded border border-slate-200 bg-white px-2.5 text-xs"
                          >
                            <option value="ALL">All Systems</option>
                            {distinctRecSystems.map((sys) => (
                              <option key={sys} value={sys}>
                                {sys}
                              </option>
                            ))}
                          </select>
                        )}
                        <Input
                          placeholder="Filter by user, email, or role..."
                          value={findingSearch}
                          onChange={(e) => setFindingSearch(e.target.value)}
                          className="h-8 w-56 text-xs"
                        />
                      </div>
                    </div>
                    {recsLoading ? (
                      <div className="py-8 flex justify-center">
                        <RefreshCw className="w-6 h-6 animate-spin text-enterprise-teal" />
                      </div>
                    ) : visibleRecommendations.length === 0 ? (
                      <p className="text-sm text-slate-500 py-4 text-center">
                        No findings match the current filter.
                      </p>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                          <thead>
                            <tr className="border-b border-slate-200">
                              <th className="text-left py-2.5 px-3 font-semibold">Identity</th>
                              <th className="text-left py-2.5 px-3 font-semibold">System / Role</th>
                              <th className="text-left py-2.5 px-3 font-semibold">Recommendation</th>
                              <th className="text-left py-2.5 px-3 font-semibold">Rationale</th>
                              <th className="text-left py-2.5 px-3 font-semibold">Status</th>
                              <th className="text-left py-2.5 px-3 font-semibold">Triage</th>
                            </tr>
                          </thead>
                          <tbody>
                            {visibleRecommendations.map((rec) => {
                              const isOrphan = !rec.user;
                              const sysName =
                                (rec as any).system_name ||
                                rec.matching_evidence?.system_name ||
                                "Target System";
                              const actionable =
                                rec.status !== "DEPROVISIONED" &&
                                rec.status !== "PENDING_DEPROVISIONING";
                              return (
                                <tr key={String(rec.id)} className="border-b border-slate-100">
                                  <td className="py-3 px-3">
                                    <div className="font-medium text-slate-900 flex items-center gap-1.5 flex-wrap">
                                      <span>{rec.user_name}</span>
                                      {rec.is_privileged && (
                                        <span className="px-1.5 py-0.5 text-[10px] font-bold uppercase bg-amber-100 text-amber-900 rounded">
                                          Privileged
                                        </span>
                                      )}
                                      {isOrphan && (
                                        <span className="px-1.5 py-0.5 text-[10px] font-bold uppercase bg-red-100 text-red-800 rounded">
                                          Orphan
                                        </span>
                                      )}
                                    </div>
                                    <div className="text-xs text-slate-500">{rec.user_email}</div>
                                  </td>
                                  <td className="py-3 px-3">
                                    <div className="font-medium text-slate-800">{sysName}</div>
                                    <div className="text-xs text-slate-500">{rec.access_level}</div>
                                  </td>
                                  <td className="py-3 px-3">
                                    <StatusBadge status={rec.ai_action} />
                                  </td>
                                  <td className="py-3 px-3 max-w-md text-xs text-slate-700">
                                    {rec.ai_citation}
                                    {rec.expires_at && (
                                      <div className="mt-1 text-[11px] text-amber-800 font-medium">
                                        Exception expires:{" "}
                                        {new Date(rec.expires_at).toLocaleDateString()}
                                      </div>
                                    )}
                                    {rec.remediation_ticket_id && (
                                      <div className="mt-1 text-[11px] font-mono text-indigo-700">
                                        ITSM Ticket: {rec.remediation_ticket_id}
                                      </div>
                                    )}
                                  </td>
                                  <td className="py-3 px-3">
                                    <StatusBadge status={rec.status} />
                                  </td>
                                  <td className="py-3 px-3">
                                    {actionable && (
                                      <div className="flex flex-wrap gap-1.5">
                                        <Button
                                          variant="outline"
                                          size="sm"
                                          onClick={() =>
                                            approveRecMutation.mutate({ id: rec.id })
                                          }
                                          disabled={approveRecMutation.isPending}
                                        >
                                          Approve
                                        </Button>
                                        <Button
                                          variant="outline"
                                          size="sm"
                                          onClick={() => {
                                            setExceptionTargetRec(rec);
                                            setExceptionExpiryDate("");
                                          }}
                                        >
                                          <Clock className="w-3 h-3 mr-1" />
                                          Exception
                                        </Button>
                                        {rec.ai_action === "DOWNGRADE" && (
                                          <Button
                                            variant="outline"
                                            size="sm"
                                            className="text-amber-800 border-amber-200 hover:bg-amber-50"
                                            onClick={() =>
                                              downgradeRecMutation.mutate({
                                                id: rec.id,
                                                targetRole: "member",
                                              })
                                            }
                                            disabled={downgradeRecMutation.isPending}
                                          >
                                            Downgrade
                                          </Button>
                                        )}
                                        <Button
                                          variant="outline"
                                          size="sm"
                                          className="text-red-700 border-red-200 hover:bg-red-50"
                                          onClick={() => revokeRecMutation.mutate(rec.id)}
                                          disabled={revokeRecMutation.isPending}
                                        >
                                          Stage Revoke
                                        </Button>
                                        <Button
                                          variant="ghost"
                                          size="sm"
                                          aria-label={`Dismiss finding for ${rec.user_email}`}
                                          onClick={() => rejectRecMutation.mutate(rec.id)}
                                        >
                                          <XCircle className="w-3.5 h-3.5 text-slate-500" />
                                        </Button>
                                      </div>
                                    )}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}
            </>
          )}

          {(focusView === "ALL" || focusView === "GATE") && (
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center space-x-2">
                      <ShieldAlert className="w-5 h-5 text-red-600" />
                      <span>Strong-Gate Deprovisioning Queue</span>
                    </CardTitle>
                    <CardDescription>
                      Two-step Separation-of-Duties gate with 10% blast-radius guardrail before live connector revocation.
                    </CardDescription>
                  </div>
                  {!canExecuteStrongGate && (
                    <span className="inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1 rounded-full bg-amber-50 text-amber-900 border border-amber-200">
                      <Lock className="w-3.5 h-3.5" />
                      SoD Policy: Security Analyst or Global Admin executes technical revocations
                    </span>
                  )}
                </div>
              </CardHeader>
              <CardContent>
                {deprovisioningQueue.length === 0 ? (
                  <p className="text-sm text-slate-500 py-4 text-center">
                    No pending revocations in the Strong-Gate queue.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-slate-200">
                          <th className="text-left py-2.5 px-3 font-semibold">Identity</th>
                          <th className="text-left py-2.5 px-3 font-semibold">Target System</th>
                          <th className="text-left py-2.5 px-3 font-semibold">Gate Status</th>
                          <th className="text-left py-2.5 px-3 font-semibold">Gate Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {deprovisioningQueue.map((item) => (
                          <tr key={String(item.id)} className="border-b border-slate-100">
                            <td className="py-3 px-3">
                              <div className="font-medium text-slate-900">{item.user_name}</div>
                              <div className="text-xs text-slate-500">{item.user_email}</div>
                            </td>
                            <td className="py-3 px-3 font-medium text-slate-800">
                              {item.system_name}
                            </td>
                            <td className="py-3 px-3">
                              <StatusBadge status={item.status} />
                              {item.status === "LOCKED_BY_GUARDRAIL" && (
                                <div className="text-[11px] text-red-600 flex items-center gap-1 mt-1">
                                  <AlertTriangle className="w-3 h-3" />
                                  Blast-radius guardrail triggered (&ge;10% org users)
                                </div>
                              )}
                            </td>
                            <td className="py-3 px-3">
                              <div className="flex flex-wrap gap-2">
                                {canExecuteStrongGate &&
                                  (item.status === "PENDING" ||
                                    item.status === "LOCKED_BY_GUARDRAIL") && (
                                    <Button
                                      size="sm"
                                      variant="outline"
                                      onClick={() => approveDeprovMutation.mutate(item.id)}
                                      disabled={approveDeprovMutation.isPending}
                                    >
                                      Approve Gate
                                    </Button>
                                  )}
                                {canExecuteStrongGate && item.status === "APPROVED" && (
                                  <Button
                                    size="sm"
                                    className="bg-red-600 hover:bg-red-700 text-white"
                                    onClick={() => executeDeprovMutation.mutate(item.id)}
                                    disabled={executeDeprovMutation.isPending}
                                  >
                                    Execute Revocation
                                  </Button>
                                )}
                                {["PENDING", "LOCKED_BY_GUARDRAIL", "APPROVED"].includes(
                                  item.status
                                ) && (
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    onClick={() => rejectDeprovMutation.mutate(item.id)}
                                  >
                                    Reject
                                  </Button>
                                )}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </Layout>
  );
};

export default ReviewDetails;
