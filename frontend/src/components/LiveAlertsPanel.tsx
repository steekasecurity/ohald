import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle, ShieldAlert, Webhook as WebhookIcon } from "lucide-react";

import { auditService } from "@/services/auditService";
import { StatusBadge } from "./StatusBadge";

export const LiveAlertsPanel = () => {
  const [activeTab, setActiveTab] = useState<"drift" | "alerts" | "webhooks">("drift");
  const queryClient = useQueryClient();

  const { data: driftResp } = useQuery({
    queryKey: ["drift-alerts"],
    queryFn: () => auditService.getDriftAlerts(),
  });

  const { data: auditResp } = useQuery({
    queryKey: ["audit-log", { panel: "alerts" }],
    queryFn: () => auditService.getAuditLog({ limit: 25 }),
  });

  const { data: webhooksResp } = useQuery({
    queryKey: ["webhooks"],
    queryFn: () => auditService.getWebhooks(),
  });

  const resolveDriftMut = useMutation({
    mutationFn: (id: string | number) => auditService.resolveDriftAlert(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["drift-alerts"] }),
  });

  const driftAlerts = (driftResp?.data || []).filter((d: any) => d.status !== "RESOLVED");
  const securityEvents = (auditResp?.data || []).filter((entry: any) => {
    const ev = String(entry.event_type || "").toLowerCase();
    return (
      entry.outcome === "FAILURE" ||
      ev.includes("guardrail") ||
      ev.includes("revoke") ||
      ev.includes("denied") ||
      ev.includes("leaver")
    );
  });
  const webhooks = webhooksResp?.data || [];

  return (
    <div className="bg-white border border-enterprise-gray rounded-lg">
      <div className="border-b border-enterprise-gray">
        <div className="flex flex-wrap items-center justify-between gap-4 p-6">
          <h2 className="text-xl font-semibold text-enterprise-text">
            Privilege Drift, Security Alerts & Webhooks
          </h2>
          <div className="flex bg-gray-100 rounded-lg p-1">
            <button
              onClick={() => setActiveTab("drift")}
              className={`px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
                activeTab === "drift"
                  ? "bg-white text-enterprise-text shadow-sm"
                  : "text-gray-600 hover:text-enterprise-text"
              }`}
            >
              Drift Alerts ({driftAlerts.length})
            </button>
            <button
              onClick={() => setActiveTab("alerts")}
              className={`px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
                activeTab === "alerts"
                  ? "bg-white text-enterprise-text shadow-sm"
                  : "text-gray-600 hover:text-enterprise-text"
              }`}
            >
              Security Events ({securityEvents.length})
            </button>
            <button
              onClick={() => setActiveTab("webhooks")}
              className={`px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
                activeTab === "webhooks"
                  ? "bg-white text-enterprise-text shadow-sm"
                  : "text-gray-600 hover:text-enterprise-text"
              }`}
            >
              Webhooks ({webhooks.length})
            </button>
          </div>
        </div>
      </div>

      <div className="p-6">
        {activeTab === "drift" && (
          <div className="space-y-3">
            {driftAlerts.length === 0 ? (
              <div className="text-sm text-gray-500 text-center py-6">
                No open privilege drift alerts detected across connected systems.
              </div>
            ) : (
              driftAlerts.map((d: any) => (
                <div
                  key={String(d.id)}
                  className="border border-red-200 bg-red-50/30 rounded-lg p-4 flex items-center justify-between gap-4"
                >
                  <div className="flex items-start gap-3">
                    <ShieldAlert className="w-5 h-5 text-red-600 mt-0.5" />
                    <div>
                      <div className="font-medium text-gray-900">
                        {d.user_email} on {d.system_name || "Target System"} ({d.access_level})
                      </div>
                      <div className="text-xs text-gray-600 mt-0.5">{d.details}</div>
                    </div>
                  </div>
                  <button
                    onClick={() => resolveDriftMut.mutate(d.id)}
                    className="px-3 py-1 text-xs font-medium bg-white border border-gray-300 rounded hover:bg-gray-50"
                  >
                    Mark Resolved
                  </button>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === "alerts" && (
          <div className="space-y-3">
            {securityEvents.length === 0 ? (
              <div className="text-sm text-gray-500 text-center py-6">
                No guardrail blocks, failures, or forced revocations recorded.
              </div>
            ) : (
              securityEvents.map((ev: any) => (
                <div key={String(ev.id)} className="border border-gray-200 rounded-lg p-4">
                  <div className="flex items-start gap-3">
                    {ev.outcome === "FAILURE" ? (
                      <AlertTriangle className="w-5 h-5 text-enterprise-error mt-0.5" />
                    ) : (
                      <CheckCircle className="w-5 h-5 text-enterprise-teal mt-0.5" />
                    )}
                    <div className="flex-1">
                      <div className="font-medium text-enterprise-text">{ev.event_type}</div>
                      <div className="text-xs text-gray-600 mt-1 font-mono">
                        {JSON.stringify(ev.metadata || {})}
                      </div>
                      <div className="text-xs text-gray-400 mt-1">
                        {ev.timestamp ? new Date(ev.timestamp).toLocaleString() : ""}
                      </div>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === "webhooks" && (
          <div className="space-y-3">
            {webhooks.length === 0 ? (
              <div className="text-sm text-gray-500 text-center py-6">
                No outbound alert webhooks configured yet. Add Slack or SIEM webhooks in Policies & Alerts.
              </div>
            ) : (
              webhooks.map((wh: any) => (
                <div
                  key={String(wh.id)}
                  className="border border-gray-200 rounded-lg p-4 flex items-center justify-between"
                >
                  <div className="flex items-center gap-3">
                    <WebhookIcon className="w-4 h-4 text-enterprise-teal" />
                    <div>
                      <div className="text-sm font-medium">{wh.url}</div>
                      <div className="text-xs text-gray-500">
                        Subscribed events: {(wh.events || []).join(", ") || "all"}
                      </div>
                    </div>
                  </div>
                  <StatusBadge status={"completed" as any} />
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
};
