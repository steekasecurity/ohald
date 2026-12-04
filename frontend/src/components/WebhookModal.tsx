import { X } from "lucide-react";
import { WebhookForm } from "./webhook/WebhookForm";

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

interface WebhookModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSave: (webhook: Partial<Webhook>) => void;
  webhook?: Webhook | null;
}

export const WebhookModal = ({ isOpen, onClose, onSave, webhook }: WebhookModalProps) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto shadow-xl">
        <div className="flex items-center justify-between p-6 border-b border-slate-200">
          <h2 className="text-xl font-semibold text-slate-900">
            {webhook ? "Edit Outbound Webhook" : "Add Outbound Webhook"}
          </h2>
          <button
            type="button"
            aria-label="Close webhook dialog"
            onClick={onClose}
            className="text-slate-500 hover:text-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6">
          <WebhookForm onSave={onSave} onCancel={onClose} webhook={webhook} />
        </div>
      </div>
    </div>
  );
};
