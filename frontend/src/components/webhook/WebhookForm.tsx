import { useEffect, useState } from "react";
import { useToast } from "@/hooks/use-toast";
import { WebhookEventSelector } from "./WebhookEventSelector";

interface Webhook {
  id: string;
  name: string;
  url: string;
  service: "slack" | "teams" | "discord" | "generic";
  status?: "connected" | "error" | "pending";
  is_active?: boolean;
  events: string[];
  lastTriggered?: string;
}

interface WebhookFormProps {
  onSave: (webhook: Partial<Webhook>) => void;
  onCancel?: () => void;
  webhook?: Webhook | null;
}

export const WebhookForm = ({ onSave, onCancel, webhook }: WebhookFormProps) => {
  const [formData, setFormData] = useState<{
    name: string;
    url: string;
    service: "slack" | "teams" | "discord" | "generic";
    is_active: boolean;
    events: string[];
  }>({
    name: "",
    url: "",
    service: "slack",
    is_active: true,
    events: ["campaign.completed", "drift.detected"],
  });
  const { toast } = useToast();

  useEffect(() => {
    if (webhook) {
      setFormData({
        name: webhook.name || "",
        url: webhook.url || "",
        service: webhook.service || "slack",
        is_active: webhook.is_active !== false,
        events: Array.isArray(webhook.events) ? webhook.events : [],
      });
    } else {
      setFormData({
        name: "",
        url: "",
        service: "slack",
        is_active: true,
        events: ["campaign.completed", "drift.detected"],
      });
    }
  }, [webhook]);

  const handleEventToggle = (eventId: string) => {
    setFormData((prev) => ({
      ...prev,
      events: prev.events.includes(eventId)
        ? prev.events.filter((e) => e !== eventId)
        : [...prev.events, eventId],
    }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();

    if (!formData.name.trim() || !formData.url.trim() || formData.events.length === 0) {
      toast({
        title: "Validation Error",
        description: "Fill in a name, HTTPS URL, and select at least one event type.",
        variant: "destructive",
      });
      return;
    }

    onSave(formData);
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label
            htmlFor="webhook-name-input"
            className="block text-sm font-medium text-slate-900 mb-1.5"
          >
            Webhook Name *
          </label>
          <input
            id="webhook-name-input"
            type="text"
            value={formData.name}
            onChange={(e) => setFormData((prev) => ({ ...prev, name: e.target.value }))}
            className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-enterprise-teal"
            placeholder="e.g., Security Team Slack"
            required
          />
        </div>

        <div>
          <label
            htmlFor="webhook-service-select"
            className="block text-sm font-medium text-slate-900 mb-1.5"
          >
            Destination Type
          </label>
          <select
            id="webhook-service-select"
            value={formData.service}
            onChange={(e) =>
              setFormData((prev) => ({
                ...prev,
                service: e.target.value as "slack" | "teams" | "discord" | "generic",
              }))
            }
            className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-enterprise-teal"
          >
            <option value="slack">Slack</option>
            <option value="teams">Microsoft Teams</option>
            <option value="discord">Discord</option>
            <option value="generic">Generic HTTPS / SIEM</option>
          </select>
        </div>
      </div>

      <div>
        <label
          htmlFor="webhook-url-input"
          className="block text-sm font-medium text-slate-900 mb-1.5"
        >
          HTTPS Endpoint URL *
        </label>
        <input
          id="webhook-url-input"
          type="url"
          value={formData.url}
          onChange={(e) => setFormData((prev) => ({ ...prev, url: e.target.value }))}
          className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm font-mono focus:outline-none focus:ring-2 focus:ring-enterprise-teal"
          placeholder="https://hooks.slack.com/services/..."
          required
        />
      </div>

      <WebhookEventSelector
        selectedEvents={formData.events}
        onEventToggle={handleEventToggle}
      />

      <label className="flex items-center gap-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={formData.is_active}
          onChange={(e) => setFormData((prev) => ({ ...prev, is_active: e.target.checked }))}
        />
        Webhook active
      </label>

      <div className="flex justify-end gap-3 pt-4 border-t border-slate-200">
        {onCancel && (
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 text-sm text-slate-700 border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors"
          >
            Cancel
          </button>
        )}
        <button
          type="submit"
          className="px-4 py-2 text-sm bg-enterprise-teal text-white font-medium rounded-lg hover:bg-enterprise-teal/90 transition-colors"
        >
          {webhook ? "Update Webhook" : "Save Webhook"}
        </button>
      </div>
    </form>
  );
};
