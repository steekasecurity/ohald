import { cn } from "@/lib/utils";

interface StatusBadgeProps {
  status: string;
  className?: string;
}

export const StatusBadge = ({ status, className }: StatusBadgeProps) => {
  const normalized = (status || "unknown").toLowerCase();

  const getStatusStyles = () => {
    switch (normalized) {
      case "connected":
      case "completed":
      case "approved":
      case "approved_manual":
      case "approved_ai":
      case "deprovisioned":
      case "executed":
      case "reconciled":
      case "resolved":
        return "bg-emerald-100 text-emerald-900 border border-emerald-200";
      case "running":
      case "active":
      case "syncing":
        return "bg-enterprise-teal text-white";
      case "pending":
      case "pending_approval":
      case "pending_deprovisioning":
      case "scheduled":
      case "dry_run_planned":
      case "planned_dry_run":
      case "escalated_to_jira":
      case "investigating":
        return "bg-amber-100 text-amber-900 border border-amber-300";
      case "error":
      case "failed":
      case "remediation_failed":
      case "locked_by_guardrail":
      case "rejected":
      case "disconnected":
      case "open":
        return "bg-rose-100 text-rose-900 border border-rose-200";
      case "inactive":
      case "paused":
      case "draft":
      default:
        return "bg-slate-100 text-slate-800 border border-slate-200";
    }
  };

  const getStatusText = () => {
    switch (normalized) {
      case "connected":
        return "Connected";
      case "pending":
        return "Pending";
      case "pending_approval":
        return "Needs Approval";
      case "pending_deprovisioning":
        return "Staged Revoke";
      case "dry_run_planned":
      case "planned_dry_run":
        return "Shadow Dry-Run";
      case "escalated_to_jira":
        return "Jira Ticket";
      case "reconciled":
        return "Verified";
      case "approved_manual":
        return "Approved";
      case "approved_ai":
        return "Auto-Verified";
      case "deprovisioned":
        return "Deprovisioned";
      case "locked_by_guardrail":
        return "Guardrail Locked";
      case "error":
      case "failed":
      case "remediation_failed":
        return "Failed";
      case "running":
      case "active":
        return "Active";
      case "syncing":
        return "Syncing";
      case "inactive":
        return "Inactive";
      case "completed":
        return "Completed";
      case "scheduled":
        return "Scheduled";
      case "paused":
        return "Paused";
      case "draft":
        return "Draft";
      case "disconnected":
        return "Disconnected";
      default:
        return (status || "Unknown").replace(/_/g, " ");
    }
  };

  return (
    <span
      className={cn(
        "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap",
        getStatusStyles(),
        className
      )}
    >
      {getStatusText()}
    </span>
  );
};
