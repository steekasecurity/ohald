import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, Plus, Settings, Trash2 } from "lucide-react";

import { StatusBadge } from "./StatusBadge";
import { WebhookModal } from "./WebhookModal";
import { Button } from "@/components/ui/button";
import { usePermission } from "@/contexts/PermissionContext";
import { useToast } from "@/hooks/use-toast";
import { webhookService } from "@/services/webhookService";
import { Webhook } from "@/types/api";

export const WebhookConfiguration = () => {
  const queryClient = useQueryClient();
  const canManageSettings = usePermission("settings.manage");
  const { data: webhooksResponse } = useQuery({
    queryKey: ["webhooks"],
    queryFn: () => webhookService.getWebhooks(),
  });
  const webhooks: any[] = webhooksResponse?.data || [];

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingWebhook, setEditingWebhook] = useState<Webhook | null>(null);
  const { toast } = useToast();

  const createMutation = useMutation({
    mutationFn: (data: any) => webhookService.createWebhook(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["webhooks"] });
      toast({ title: "Webhook Added", description: "Outbound event subscription saved." });
      setIsModalOpen(false);
    },
    onError: (err: Error) => {
      toast({ title: "Could Not Save Webhook", description: err.message, variant: "destructive" });
    },
  });

  const updateMutation = useMutation({
    mutationFn: (data: { id: string; webhook: Partial<Webhook> }) =>
      webhookService.updateWebhook(data.id, data.webhook),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["webhooks"] });
      toast({ title: "Webhook Updated" });
      setIsModalOpen(false);
    },
    onError: (err: Error) => {
      toast({ title: "Webhook Update Failed", description: err.message, variant: "destructive" });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => webhookService.deleteWebhook(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["webhooks"] });
      toast({ title: "Webhook Deleted" });
    },
    onError: (err: Error) => {
      toast({ title: "Delete Failed", description: err.message, variant: "destructive" });
    },
  });

  const testMutation = useMutation({
    mutationFn: (id: string) => webhookService.testWebhook(id),
    onSuccess: (resp) => {
      queryClient.invalidateQueries({ queryKey: ["webhooks"] });
      toast({
        title: "Test Ping Dispatched",
        description: `Endpoint responded (${resp.data?.status || "sent"}).`,
      });
    },
    onError: (err: Error) => {
      toast({ title: "Test Ping Failed", description: err.message, variant: "destructive" });
    },
  });

  const handleAddWebhook = () => {
    setEditingWebhook(null);
    setIsModalOpen(true);
  };

  const handleEditWebhook = (webhook: Webhook) => {
    setEditingWebhook(webhook);
    setIsModalOpen(true);
  };

  const handleSaveWebhook = (webhookData: Partial<Webhook>) => {
    if (editingWebhook) {
      updateMutation.mutate({ id: String(editingWebhook.id), webhook: webhookData });
    } else {
      createMutation.mutate(webhookData as Webhook);
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-lg border border-slate-200 p-6">
        <div className="flex flex-wrap justify-between items-center gap-4 mb-6">
          <div>
            <h2 className="text-lg font-semibold text-slate-900 mb-1">
              Outbound SIEM, Slack & Teams Webhooks
            </h2>
            <p className="text-sm text-slate-600">
              Subscribe external endpoints to HMAC-signed review, revocation, and drift events.
            </p>
          </div>
          {canManageSettings && (
            <Button
              onClick={handleAddWebhook}
              className="bg-enterprise-teal hover:bg-enterprise-teal/90"
            >
              <Plus className="w-4 h-4 mr-1.5" />
              Add Webhook
            </Button>
          )}
        </div>

        <div className="space-y-3">
          {webhooks.map((webhook) => {
            const isActive = webhook.is_active !== false;
            const lastPing = webhook.last_triggered_at || webhook.lastTriggered;
            const eventsList = Array.isArray(webhook.events) ? webhook.events : [];
            return (
              <div
                key={String(webhook.id)}
                className="border border-slate-200 rounded-lg p-4 hover:shadow-sm transition-shadow"
              >
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="font-semibold text-slate-900">
                        {webhook.name || "Outbound Webhook"}
                      </h3>
                      <span className="text-xs uppercase font-medium px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                        {webhook.service || "generic"}
                      </span>
                      <StatusBadge status={isActive ? "ACTIVE" : "INACTIVE"} />
                    </div>
                    <p className="text-xs font-mono text-slate-600 max-w-xl truncate">
                      {webhook.url}
                    </p>
                    <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
                      <span>Events: {eventsList.join(", ") || "All"}</span>
                      {lastPing && (
                        <span>Last triggered: {new Date(lastPing).toLocaleString()}</span>
                      )}
                    </div>
                  </div>
                  {canManageSettings && (
                    <div className="flex items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => testMutation.mutate(String(webhook.id))}
                        disabled={testMutation.isPending}
                      >
                        <Play className="w-3.5 h-3.5 mr-1" />
                        Test Ping
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        aria-label={`Edit webhook ${webhook.name || webhook.id}`}
                        onClick={() => handleEditWebhook(webhook)}
                      >
                        <Settings className="w-3.5 h-3.5" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete webhook ${webhook.name || webhook.id}`}
                        onClick={() => deleteMutation.mutate(String(webhook.id))}
                      >
                        <Trash2 className="w-4 h-4 text-red-600" />
                      </Button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          {webhooks.length === 0 && (
            <div className="text-center py-8 text-slate-500 text-sm">
              <p className="mb-2">No outbound webhooks configured yet.</p>
              {canManageSettings && (
                <button
                  type="button"
                  onClick={handleAddWebhook}
                  className="text-enterprise-teal font-medium hover:underline"
                >
                  Add your first webhook
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      <WebhookModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onSave={handleSaveWebhook}
        webhook={editingWebhook as any}
      />
    </div>
  );
};
