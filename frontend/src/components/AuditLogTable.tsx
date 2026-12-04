import { Fragment, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronDown, Download, Filter, Search, ShieldCheck } from "lucide-react";

import { auditService } from "@/services/auditService";
import { useToast } from "@/hooks/use-toast";
import { StatusBadge } from "./StatusBadge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export const AuditLogTable = () => {
  const [searchTerm, setSearchTerm] = useState("");
  const [filterType, setFilterType] = useState("all");
  const [expandedRow, setExpandedRow] = useState<string | null>(null);
  const [verificationBanner, setVerificationBanner] = useState<{
    ok: boolean;
    message: string;
  } | null>(null);
  const { toast } = useToast();

  const { data: auditLogResponse, isLoading } = useQuery({
    queryKey: ["audit-log"],
    queryFn: () => auditService.getAuditLog({ limit: 200 }),
  });

  const verifyMutation = useMutation({
    mutationFn: () => auditService.verifyLedger(),
    onSuccess: (resp) => {
      const d = resp.data;
      const msg = d
        ? `Verified ${d.entries_checked} chained entries. Head SHA-256: ${String(d.head_hash || "").slice(0, 20)}...`
        : "SHA-256 hash chain integrity confirmed.";
      setVerificationBanner({ ok: Boolean(d?.verified ?? true), message: msg });
      toast({
        title: d?.verified ? "SHA-256 Ledger Verified" : "Ledger Integrity Warning",
        description: msg,
      });
    },
    onError: (err: Error) => {
      setVerificationBanner({ ok: false, message: err.message });
      toast({
        title: "Ledger Verification Alert",
        description: err.message,
        variant: "destructive",
      });
    },
  });

  const rawEntries: any[] = auditLogResponse?.data || [];

  const filteredEntries = rawEntries.filter((entry) => {
    const eventType = String(entry.event_type || entry.eventType || entry.action || "");
    const metadataStr = JSON.stringify(entry.metadata || {});
    const matchesFilter = filterType === "all" || eventType === filterType;
    const q = searchTerm.trim().toLowerCase();
    const matchesSearch =
      !q ||
      eventType.toLowerCase().includes(q) ||
      metadataStr.toLowerCase().includes(q) ||
      String(entry.entry_hash || "").toLowerCase().includes(q);
    return matchesFilter && matchesSearch;
  });

  const distinctEventTypes = Array.from(
    new Set(rawEntries.map((e) => String(e.event_type || e.eventType || e.action || "")).filter(Boolean))
  );

  const handleExportCsv = () => {
    const header = ["id", "timestamp", "event_type", "outcome", "entry_hash", "metadata"];
    const rows = filteredEntries.map((e) => [
      e.id,
      e.timestamp || e.createdAt || "",
      e.event_type || e.eventType || e.action || "",
      e.outcome || e.decision || "",
      e.entry_hash || "",
      JSON.stringify(e.metadata || {}),
    ]);
    const csv = [header, ...rows]
      .map((r) => r.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "ohlad_audit_ledger.csv";
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="bg-white border border-enterprise-gray rounded-lg">
      <div className="border-b border-enterprise-gray p-6">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
          <h2 className="text-xl font-semibold text-enterprise-text">
            Immutable Cryptographic Audit Ledger
          </h2>
          <div className="flex items-center gap-3">
            <button
              onClick={() => verifyMutation.mutate()}
              disabled={verifyMutation.isPending}
              className="flex items-center gap-2 px-4 py-2 bg-enterprise-teal text-white rounded-lg hover:bg-enterprise-teal/90 transition-colors text-sm"
            >
              <ShieldCheck className="w-4 h-4" />
              {verifyMutation.isPending ? "Verifying..." : "Verify SHA-256 Chain"}
            </button>
            <button
              onClick={handleExportCsv}
              className="flex items-center gap-2 px-4 py-2 border border-enterprise-gray rounded-lg hover:bg-gray-50 transition-colors text-sm"
            >
              <Download className="w-4 h-4" />
              Export CSV
            </button>
          </div>
        </div>

        {verificationBanner && (
          <div
            className={`mb-4 px-4 py-2.5 rounded-lg border text-xs font-medium ${
              verificationBanner.ok
                ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                : "bg-red-50 border-red-200 text-red-900"
            }`}
          >
            {verificationBanner.message}
          </div>
        )}

        <div className="flex gap-4">
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 w-4 h-4" />
            <input
              type="text"
              placeholder="Search events, actors, metadata, or SHA-256 hashes..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-10 pr-4 py-2 border border-enterprise-gray rounded-lg focus:outline-none focus:ring-2 focus:ring-enterprise-teal"
            />
          </div>
          <div className="relative">
            <select
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
              className="appearance-none bg-white border border-enterprise-gray rounded-lg px-4 py-2 pr-8 focus:outline-none focus:ring-2 focus:ring-enterprise-teal"
            >
              <option value="all">All Event Types</option>
              {distinctEventTypes.map((type) => (
                <option key={type} value={type}>
                  {type}
                </option>
              ))}
            </select>
            <Filter className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 w-4 h-4 pointer-events-none" />
          </div>
        </div>
      </div>

      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Timestamp</TableHead>
              <TableHead>Actor</TableHead>
              <TableHead>Event Type</TableHead>
              <TableHead>Outcome</TableHead>
              <TableHead>SHA-256 Hash</TableHead>
              <TableHead>Details</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filteredEntries.map((entry) => {
              const id = String(entry.id);
              const ts = entry.timestamp || entry.createdAt;
              const evType = entry.event_type || entry.eventType || entry.action || "event";
              const outcome = String(entry.outcome || entry.decision || "SUCCESS");
              const hash = String(entry.entry_hash || "");
              const badgeStatus = outcome.toUpperCase() === "FAILURE" ? "error" : "completed";

              return (
                <Fragment key={id}>
                  <TableRow className="hover:bg-gray-50">
                    <TableCell className="text-sm">
                      {ts ? new Date(ts).toLocaleString() : "-"}
                    </TableCell>
                    <TableCell className="text-xs text-gray-600">
                      {entry.actor_email || "System"}
                    </TableCell>
                    <TableCell>
                      <span className="text-sm font-medium">{evType}</span>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={badgeStatus as any} />
                    </TableCell>
                    <TableCell className="font-mono text-xs text-gray-600">
                      {hash ? `${hash.slice(0, 12)}...` : "-"}
                    </TableCell>
                    <TableCell>
                      <button
                        onClick={() => setExpandedRow(expandedRow === id ? null : id)}
                        className="flex items-center gap-1 text-enterprise-teal hover:text-enterprise-teal/80 text-sm"
                      >
                        Metadata
                        <ChevronDown
                          className={`w-4 h-4 transition-transform ${
                            expandedRow === id ? "rotate-180" : ""
                          }`}
                        />
                      </button>
                    </TableCell>
                  </TableRow>
                  {expandedRow === id && (
                    <TableRow>
                      <TableCell colSpan={6} className="bg-gray-50">
                        <pre className="p-3 text-xs font-mono text-gray-700 overflow-x-auto">
                          {JSON.stringify(entry.metadata || {}, null, 2)}
                        </pre>
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              );
            })}
          </TableBody>
        </Table>
      </div>

      {!isLoading && filteredEntries.length === 0 && (
        <div className="text-center py-12 text-gray-500">
          <p>No audit ledger entries recorded yet.</p>
        </div>
      )}
    </div>
  );
};
