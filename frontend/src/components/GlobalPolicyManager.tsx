import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pause, Play, Plus, Shield, Trash2 } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { usePermission } from "@/contexts/PermissionContext";
import { useToast } from "@/hooks/use-toast";
import { systemService } from "@/services/systemService";

const DIRECTIVE_PRESETS = [
  { label: "Standard Member", value: "member" },
  { label: "Salesforce Clone", value: "clone:template.ae@steekasecurity.demo" },
  { label: "Zoom Phone Auto-DID", value: "zoom_phone:auto" },
];

export const GlobalPolicyManager = () => {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const canManageSettings = usePermission("settings.manage");

  const [name, setName] = useState("");
  const [ruleType, setRuleType] = useState("BIRTHRIGHT");
  const [enforcementMode, setEnforcementMode] = useState("REQUIRE_APPROVAL");
  const [targetSystem, setTargetSystem] = useState("");
  const [department, setDepartment] = useState("");
  const [roleValue, setRoleValue] = useState("");

  const { data: policiesResp } = useQuery({
    queryKey: ["global-policies"],
    queryFn: () => systemService.getPolicies(),
  });
  const { data: systemsResp } = useQuery({
    queryKey: ["systems"],
    queryFn: () => systemService.getSystems(),
  });

  const createMut = useMutation({
    mutationFn: (payload: Record<string, any>) => systemService.createPolicy(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["global-policies"] });
      setName("");
      setDepartment("");
      setRoleValue("");
      toast({ title: "Policy Saved", description: "Lifecycle or guardrail rule is now active." });
    },
    onError: (err: any) => {
      toast({
        title: "Failed to Save Policy",
        description: err?.message || "Admin role is required to modify global policies.",
        variant: "destructive",
      });
    },
  });

  const toggleMut = useMutation({
    mutationFn: ({ id, is_active }: { id: string | number; is_active: boolean }) =>
      systemService.updatePolicy(id, { is_active }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["global-policies"] });
      toast({ title: "Policy Status Updated" });
    },
    onError: (err: any) => {
      toast({
        title: "Update Failed",
        description: err?.message || "Could not update policy.",
        variant: "destructive",
      });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string | number) => systemService.deletePolicy(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["global-policies"] });
      toast({ title: "Policy Removed" });
    },
    onError: (err: any) => {
      toast({
        title: "Delete Failed",
        description: err?.message || "Could not delete policy.",
        variant: "destructive",
      });
    },
  });

  const policies: any[] = policiesResp?.data || [];
  const systems: any[] = systemsResp?.data || [];

  const getSystemLabel = (id?: number | string | null) => {
    if (!id) return "All Connected Systems";
    const match = systems.find((s) => String(s.id) === String(id));
    return match ? match.name : `System #${id}`;
  };

  const handleCreate = () => {
    if (!name.trim()) return;
    createMut.mutate({
      name: name.trim(),
      rule_type: ruleType,
      enforcement_mode: enforcementMode,
      target_system: targetSystem ? Number(targetSystem) : null,
      restricted_department: department.trim(),
      restricted_role: roleValue.trim(),
      is_active: true,
    });
  };

  return (
    <Card className="border-slate-200">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-lg">
          <Shield className="w-5 h-5 text-enterprise-teal" />
          <span>Onboarding, Offboarding & Access Guardrail Policies</span>
        </CardTitle>
        <CardDescription>
          Automate Day-1 access grants (including <code>clone:rep@company.com</code> for Salesforce or{" "}
          <code>zoom_phone:auto</code>), cross-system Leaver cutoffs, and department deny rules.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {canManageSettings && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 bg-slate-50 p-4 rounded-lg border border-slate-200">
            <div>
              <Label htmlFor="policy-name-input">Policy Name</Label>
              <Input
                id="policy-name-input"
                placeholder="e.g. Sales Day-1 Salesforce Clone"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="policy-rule-type">Rule Type</Label>
              <select
                id="policy-rule-type"
                value={ruleType}
                onChange={(e) => setRuleType(e.target.value)}
                className="w-full h-10 rounded-md border border-input bg-white px-3 text-sm"
              >
                <option value="BIRTHRIGHT">BIRTHRIGHT (Day-1 Onboarding Grant)</option>
                <option value="LEAVER_REVOKE">LEAVER_REVOKE (Offboarding Cutoff)</option>
                <option value="DENY">DENY (Department/Role Guardrail)</option>
                <option value="MANDATORY">MANDATORY (Required Baseline)</option>
              </select>
            </div>
            <div>
              <Label htmlFor="policy-enforcement-mode">Enforcement Mode</Label>
              <select
                id="policy-enforcement-mode"
                value={enforcementMode}
                onChange={(e) => setEnforcementMode(e.target.value)}
                className="w-full h-10 rounded-md border border-input bg-white px-3 text-sm"
              >
                <option value="DRY_RUN">DRY_RUN (Shadow Preview Only)</option>
                <option value="REQUIRE_APPROVAL">REQUIRE_APPROVAL (Queue for Analyst)</option>
                <option value="AUTO_ENFORCE">AUTO_ENFORCE (Immediate Execution)</option>
              </select>
            </div>
            <div>
              <Label htmlFor="policy-target-system">Target System (Blank = All Systems)</Label>
              <select
                id="policy-target-system"
                value={targetSystem}
                onChange={(e) => setTargetSystem(e.target.value)}
                className="w-full h-10 rounded-md border border-input bg-white px-3 text-sm"
              >
                <option value="">All Connected Systems</option>
                {systems.map((s) => (
                  <option key={String(s.id)} value={String(s.id)}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="policy-dept-input">Department Filter (Optional)</Label>
              <Input
                id="policy-dept-input"
                placeholder="e.g. Sales or Engineering"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="policy-role-input">Target Role / Automation Directive</Label>
              <Input
                id="policy-role-input"
                placeholder="member, clone:ae@company.com, or zoom_phone:auto"
                value={roleValue}
                onChange={(e) => setRoleValue(e.target.value)}
              />
              <div className="flex flex-wrap gap-1.5 mt-1.5">
                {DIRECTIVE_PRESETS.map((preset) => (
                  <button
                    key={preset.value}
                    type="button"
                    onClick={() => setRoleValue(preset.value)}
                    className="text-[11px] px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-700 hover:bg-slate-100"
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="md:col-span-3 flex justify-end">
              <Button
                onClick={handleCreate}
                disabled={!name.trim() || createMut.isPending}
                className="bg-enterprise-teal hover:bg-enterprise-teal/90"
              >
                <Plus className="w-4 h-4 mr-1.5" />
                Add Policy
              </Button>
            </div>
          </div>
        )}

        <div className="space-y-2.5">
          {policies.length === 0 ? (
            <p className="text-sm text-slate-500 text-center py-4">
              No policies configured yet. Add a Leaver cutoff or Day-1 birthright rule above.
            </p>
          ) : (
            policies.map((p) => (
              <div
                key={String(p.id)}
                className="flex flex-wrap items-center justify-between gap-3 border border-slate-200 bg-white rounded-lg px-4 py-3 text-sm"
              >
                <div className="space-y-1">
                  <div className="font-semibold text-slate-900 flex flex-wrap items-center gap-2">
                    <span>{p.name}</span>
                    <span className="text-xs font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-800">
                      {p.rule_type}
                    </span>
                    <span className="text-xs font-mono px-2 py-0.5 rounded bg-amber-50 text-amber-900">
                      {p.enforcement_mode}
                    </span>
                    <StatusBadge status={p.is_active !== false ? "ACTIVE" : "INACTIVE"} />
                  </div>
                  <div className="text-xs text-slate-600">
                    Target: <strong>{getSystemLabel(p.target_system)}</strong> | Dept:{" "}
                    <strong>{p.restricted_department || "Any"}</strong> | Directive:{" "}
                    <code>{p.restricted_role || "Account-Wide"}</code>
                  </div>
                </div>
                {canManageSettings && (
                  <div className="flex items-center gap-1.5">
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={
                        p.is_active !== false ? `Pause policy ${p.name}` : `Activate policy ${p.name}`
                      }
                      onClick={() =>
                        toggleMut.mutate({ id: p.id, is_active: p.is_active === false })
                      }
                    >
                      {p.is_active !== false ? (
                        <>
                          <Pause className="w-3.5 h-3.5 mr-1" />
                          Pause
                        </>
                      ) : (
                        <>
                          <Play className="w-3.5 h-3.5 mr-1" />
                          Activate
                        </>
                      )}
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => deleteMut.mutate(p.id)}
                      aria-label={`Delete policy ${p.name}`}
                    >
                      <Trash2 className="w-4 h-4 text-red-600" />
                    </Button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </CardContent>
    </Card>
  );
};
