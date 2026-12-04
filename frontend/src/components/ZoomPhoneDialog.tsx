import { useState } from "react";
import { Eye, Lock, PhoneCall, Play } from "lucide-react";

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

interface ZoomPhoneDialogProps {
  system: any | null;
  onClose: () => void;
  isPending: boolean;
  onAssign: (
    systemId: string | number,
    payload: {
      user_email: string;
      preferred_area_code?: string;
      site_id?: string;
      dry_run?: boolean;
    },
    onResult: (data: any) => void
  ) => void;
}

export const ZoomPhoneDialog = ({
  system,
  onClose,
  isPending,
  onAssign,
}: ZoomPhoneDialogProps) => {
  const canManageSystem = usePermission("system.manage");
  const [userEmail, setUserEmail] = useState("maya.patel@steekasecurity.demo");
  const [areaCode, setAreaCode] = useState("+1415");
  const [siteId, setSiteId] = useState("");
  const [result, setResult] = useState<any | null>(null);

  const runAssign = (dryRun: boolean) => {
    if (!system || !userEmail.trim()) return;
    onAssign(
      system.id,
      {
        user_email: userEmail.trim(),
        preferred_area_code: areaCode.trim() || undefined,
        site_id: siteId.trim() || undefined,
        dry_run: dryRun,
      },
      (data) => setResult(data)
    );
  };

  return (
    <Dialog open={!!system} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <PhoneCall className="w-4 h-4 text-enterprise-teal" />
            Auto-Assign Zoom Phone DID ({system?.name})
          </DialogTitle>
          <DialogDescription>
            Picks an unassigned Zoom Phone number from your inventory (`GET /v2/phone/numbers?type=unassigned`), enables Zoom Phone, and assigns the DID. Numbers are reclaimed automatically on offboarding.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div>
            <Label htmlFor="zoom-user-email">Zoom User Email</Label>
            <Input
              id="zoom-user-email"
              placeholder="rep@company.com"
              value={userEmail}
              onChange={(e) => setUserEmail(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="zoom-area-code">Preferred Area Code (Optional)</Label>
              <Input
                id="zoom-area-code"
                placeholder="+1415 or 415"
                value={areaCode}
                onChange={(e) => setAreaCode(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="zoom-site-id">Zoom Site ID (Optional)</Label>
              <Input
                id="zoom-site-id"
                placeholder="site_west_01"
                value={siteId}
                onChange={(e) => setSiteId(e.target.value)}
              />
            </div>
          </div>

          {result && (
            <pre className="bg-slate-900 text-emerald-300 rounded p-3 text-xs overflow-x-auto">
              {JSON.stringify(result, null, 2)}
            </pre>
          )}

          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              className="flex-1"
              disabled={!userEmail.trim() || isPending}
              onClick={() => runAssign(true)}
            >
              <Eye className="w-4 h-4 mr-1" />
              Dry-Run Pick DID
            </Button>
            {canManageSystem ? (
              <Button
                type="button"
                className="flex-1 bg-enterprise-teal hover:bg-enterprise-teal/90"
                disabled={!userEmail.trim() || isPending}
                onClick={() => runAssign(false)}
              >
                <Play className="w-4 h-4 mr-1" />
                Assign Phone Number
              </Button>
            ) : (
              <div className="flex-1 flex items-center justify-center gap-1.5 text-xs text-slate-600 bg-slate-100 rounded-md px-3 py-2">
                <Lock className="w-3.5 h-3.5 text-slate-500" />
                <span>Admin required for live DID</span>
              </div>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
