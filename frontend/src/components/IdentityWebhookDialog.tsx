import { useState } from "react";
import { Radio, UserCheck, UserMinus } from "lucide-react";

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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface IdentityWebhookDialogProps {
  system: any | null;
  onClose: () => void;
  onSimulate: (
    systemId: string | number,
    payload: Record<string, any>,
    onResult: (result: any) => void
  ) => void;
  isPending: boolean;
}

export const IdentityWebhookDialog = ({
  system,
  onClose,
  onSimulate,
  isPending,
}: IdentityWebhookDialogProps) => {
  const [eventType, setEventType] = useState("SUSPEND_USER");
  const [email, setEmail] = useState("jordan.lee@steekasecurity.demo");
  const [fullName, setFullName] = useState("Jordan Lee");
  const [department, setDepartment] = useState("Engineering");
  const [title, setTitle] = useState("Staff Platform Engineer");
  const [lastResult, setLastResult] = useState<any>(null);

  if (!system) return null;

  const webhookPath = `/api/webhooks/identity/${system.id}/`;

  const triggerSimulation = (overrideEvent?: string) => {
    const selectedEvent = overrideEvent || eventType;
    const gwsPayload = {
      kind: "admin#reports#activity",
      id: { applicationName: "admin" },
      events: [
        {
          type: "USER_SETTINGS",
          name: selectedEvent,
          parameters: [
            { name: "USER_EMAIL", value: email },
            { name: "FULL_NAME", value: fullName },
            { name: "DEPARTMENT", value: department },
            { name: "TITLE", value: title },
          ],
        },
      ],
    };
    onSimulate(system.id, gwsPayload, (data) => setLastResult(data));
  };

  return (
    <Dialog open={!!system} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Radio className="w-5 h-5 text-enterprise-teal" />
            <span>Inbound Identity Lifecycle Webhook ({system.name})</span>
          </DialogTitle>
          <DialogDescription>
            Receive cryptographically verified Google Workspace Admin SDK push notifications (
            <code>X-Goog-Channel-Token</code>) or HMAC-SHA256 webhooks (
            <code>X-Ohlad-Signature</code>) when a user is enabled/created or disabled/suspended.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="bg-slate-900 text-emerald-300 rounded-md p-3 font-mono text-xs space-y-1">
            <div className="text-slate-400">POST Endpoint (configure `webhook_secret` in System Credentials):</div>
            <div className="select-all break-all font-semibold">{webhookPath}</div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Google Workspace / IdP Event</Label>
              <Select value={eventType} onValueChange={setEventType}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="CREATE_USER">CREATE_USER (Joiner Provisioning)</SelectItem>
                  <SelectItem value="UNSUSPEND_USER">UNSUSPEND_USER (Re-enable Identity)</SelectItem>
                  <SelectItem value="SUSPEND_USER">SUSPEND_USER (Leaver Kill-Switch)</SelectItem>
                  <SelectItem value="DELETE_USER">DELETE_USER (Permanent Deprovision)</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>Target User Email</Label>
              <Input value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <Label>Full Name</Label>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div>
              <Label>Department (for Birthright Policies)</Label>
              <Input value={department} onChange={(e) => setDepartment(e.target.value)} />
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              className="flex-1 border-emerald-600 text-emerald-700 hover:bg-emerald-50"
              disabled={!email || isPending}
              onClick={() => triggerSimulation("CREATE_USER")}
            >
              <UserCheck className="w-4 h-4 mr-1.5" />
              Simulate User Enabled (Joiner)
            </Button>
            <Button
              type="button"
              variant="outline"
              className="flex-1 border-red-600 text-red-700 hover:bg-red-50"
              disabled={!email || isPending}
              onClick={() => triggerSimulation("SUSPEND_USER")}
            >
              <UserMinus className="w-4 h-4 mr-1.5" />
              Simulate User Disabled (Leaver)
            </Button>
          </div>

          <Button
            type="button"
            onClick={() => triggerSimulation()}
            disabled={!email || isPending}
            className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
          >
            {isPending ? "Dispatching Event..." : `Fire ${eventType} Webhook Event`}
          </Button>

          {lastResult && (
            <div className="bg-emerald-50 border border-emerald-200 rounded p-3 text-xs space-y-1">
              <div className="font-semibold text-emerald-900">
                Transition: {lastResult.transition} | Event: {lastResult.event} ({lastResult.email})
              </div>
              <div className="text-emerald-800">
                Identity Active: <strong>{String(lastResult.is_active)}</strong> | Automated JML Actions Queued/Executed:{" "}
                <strong>{lastResult.actions_created ?? 0}</strong>
              </div>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
};
