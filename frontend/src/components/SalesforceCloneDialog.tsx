import { useEffect, useState } from "react";
import { Copy, Eye, Lock, Play, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { usePermission } from "@/contexts/PermissionContext";
import { systemService } from "@/services/systemService";

interface SalesforceCloneDialogProps {
  system: any | null;
  onClose: () => void;
  isPending: boolean;
  onClone: (
    systemId: string | number,
    payload: {
      source_user: string;
      target_email: string;
      target_first_name?: string;
      target_last_name?: string;
      dry_run?: boolean;
    },
    onResult: (data: any) => void
  ) => void;
}

export const SalesforceCloneDialog = ({
  system,
  onClose,
  isPending,
  onClone,
}: SalesforceCloneDialogProps) => {
  const canManageSystem = usePermission("system.manage");
  const [sourceUser, setSourceUser] = useState("template.ae@steekasecurity.demo");
  const [targetEmail, setTargetEmail] = useState("newhire.ae@steekasecurity.demo");
  const [firstName, setFirstName] = useState("Taylor");
  const [lastName, setLastName] = useState("Closer");
  const [discovering, setDiscovering] = useState(false);
  const [discoverError, setDiscoverError] = useState<string | null>(null);
  const [blueprint, setBlueprint] = useState<any | null>(null);
  const [cloneResult, setCloneResult] = useState<any | null>(null);

  useEffect(() => {
    if (!system) return;
    setDiscoverError(null);
    setBlueprint(null);
    setCloneResult(null);
  }, [system?.id]);

  const handleDiscover = async () => {
    if (!system || !sourceUser.trim()) return;
    setDiscovering(true);
    setDiscoverError(null);
    try {
      const resp = await systemService.discoverSalesforceUser(system.id, sourceUser.trim());
      setBlueprint(resp.data);
    } catch (err: any) {
      setDiscoverError(err?.message || "Failed to discover Salesforce user entitlements.");
    } finally {
      setDiscovering(false);
    }
  };

  const triggerClone = (dryRun: boolean) => {
    if (!system || !sourceUser.trim() || !targetEmail.trim()) return;
    onClone(
      system.id,
      {
        source_user: sourceUser.trim(),
        target_email: targetEmail.trim(),
        target_first_name: firstName.trim(),
        target_last_name: lastName.trim(),
        dry_run: dryRun,
      },
      (data) => {
        setCloneResult(data);
        if (data?.blueprint) setBlueprint(data.blueprint);
      }
    );
  };

  return (
    <Dialog open={!!system} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Copy className="w-4 h-4 text-enterprise-teal" />
            Clone Salesforce User Profile & Discover Entitlements ({system?.name})
          </DialogTitle>
          <DialogDescription>
            Dynamically discovers Profile, Role, Feature Licenses, Managed Packages, PermSet Groups, PermSets, Queues, and Territories on a reference user. Tip: Use `clone:email@corp.com` in Day-1 JML policies for automatic Joiner cloning.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="flex gap-2 items-end">
            <div className="flex-1">
              <Label htmlFor="sf-source-user">Reference Source User (Email or 005 User ID)</Label>
              <Input
                id="sf-source-user"
                placeholder="template.ae@company.com"
                value={sourceUser}
                onChange={(e) => setSourceUser(e.target.value)}
              />
            </div>
            <Button
              type="button"
              variant="outline"
              disabled={!sourceUser.trim() || discovering}
              onClick={handleDiscover}
            >
              <Search className="w-4 h-4 mr-1" />
              {discovering ? "Discovering..." : "Discover Elements"}
            </Button>
          </div>

          {discoverError && (
            <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded p-2">
              {discoverError}
            </div>
          )}

          {blueprint?.source_user && (
            <div className="bg-slate-50 border border-slate-200 rounded p-3 text-xs space-y-1.5">
              <div className="font-semibold text-slate-900">
                Discovered Blueprint: {blueprint.source_user.name} ({blueprint.source_user.email})
              </div>
              <div className="grid grid-cols-2 gap-1 text-slate-700">
                <div>Profile: <strong>{blueprint.source_user.profile_name || "Standard"}</strong></div>
                <div>Role: <strong>{blueprint.source_user.user_role_name || "AE"}</strong></div>
                <div>Feature Licenses: <strong>{blueprint.permission_set_licenses?.length || 0}</strong></div>
                <div>Managed Packages: <strong>{blueprint.package_licenses?.length || 0}</strong></div>
                <div>PermSet Groups: <strong>{blueprint.permission_set_groups?.length || 0}</strong></div>
                <div>Permission Sets: <strong>{blueprint.permission_sets?.length || 0}</strong></div>
                <div>Queues & Groups: <strong>{blueprint.public_groups_and_queues?.length || 0}</strong></div>
                <div>Territories: <strong>{blueprint.territories?.length || 0}</strong></div>
              </div>
              {Object.keys(blueprint.source_user.custom_fields || {}).length > 0 && (
                <div className="text-slate-600">
                  Custom `__c` Fields:{" "}
                  <code>{JSON.stringify(blueprint.source_user.custom_fields)}</code>
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-3 gap-3">
            <div>
              <Label htmlFor="sf-target-email">Target User Email</Label>
              <Input
                id="sf-target-email"
                placeholder="newhire.ae@company.com"
                value={targetEmail}
                onChange={(e) => setTargetEmail(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="sf-first-name">First Name</Label>
              <Input
                id="sf-first-name"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                placeholder="Taylor"
              />
            </div>
            <div>
              <Label htmlFor="sf-last-name">Last Name</Label>
              <Input
                id="sf-last-name"
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                placeholder="Closer"
              />
            </div>
          </div>

          {cloneResult && (
            <pre className="bg-slate-900 text-emerald-300 rounded p-3 text-xs overflow-x-auto max-h-40">
              {JSON.stringify(cloneResult, null, 2)}
            </pre>
          )}

          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              className="flex-1"
              disabled={!sourceUser.trim() || !targetEmail.trim() || isPending}
              onClick={() => triggerClone(true)}
            >
              <Eye className="w-4 h-4 mr-1" />
              Dry-Run Preview
            </Button>
            {canManageSystem ? (
              <Button
                type="button"
                className="flex-1 bg-enterprise-teal hover:bg-enterprise-teal/90"
                disabled={!sourceUser.trim() || !targetEmail.trim() || isPending}
                onClick={() => triggerClone(false)}
              >
                <Play className="w-4 h-4 mr-1" />
                Execute Live Clone
              </Button>
            ) : (
              <div className="flex-1 flex items-center justify-center gap-1.5 text-xs text-slate-600 bg-slate-100 rounded-md px-3 py-2">
                <Lock className="w-3.5 h-3.5 text-slate-500" />
                <span>Admin required for live clone</span>
              </div>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
