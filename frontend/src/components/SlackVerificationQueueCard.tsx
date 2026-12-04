import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ExternalLink, MessageSquare, XCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useToast } from "@/hooks/use-toast";
import { systemService } from "@/services/systemService";

export const SlackVerificationQueueCard = () => {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data: verifResp } = useQuery({
    queryKey: ["slack-verifications"],
    queryFn: () => systemService.getVerifications(),
  });

  const approveMut = useMutation({
    mutationFn: (id: string | number) => systemService.approveVerification(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["slack-verifications"] });
      queryClient.invalidateQueries({ queryKey: ["systems"] });
      queryClient.invalidateQueries({ queryKey: ["campaigns"] });
      queryClient.invalidateQueries({ queryKey: ["recommendations"] });
      toast({
        title: "Disconnected Roster Approved",
        description: "Users imported and open access review campaigns updated automatically.",
      });
    },
    onError: (err: any) => {
      toast({
        title: "Approval Failed",
        description: err?.message || "Could not approve Slack evidence.",
        variant: "destructive",
      });
    },
  });

  const rejectMut = useMutation({
    mutationFn: (id: string | number) => systemService.rejectVerification(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["slack-verifications"] });
      toast({
        title: "Evidence Rejected",
        description: "Marked rejected so the app owner can submit updated evidence.",
      });
    },
    onError: (err: any) => {
      toast({
        title: "Reject Failed",
        description: err?.message || "Could not reject evidence.",
        variant: "destructive",
      });
    },
  });

  const items: any[] = verifResp?.data || [];
  if (items.length === 0) return null;

  return (
    <Card id="slack-queue" className="border-amber-200 bg-amber-50/40">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-lg">
          <MessageSquare className="w-5 h-5 text-enterprise-teal" />
          <span>Pending Slack Evidence Verifications ({items.length})</span>
        </CardTitle>
        <CardDescription>
          Review CSV, screenshot, or text user rosters submitted by app owners in Slack or uploaded manually before importing into active reviews.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {items.map((item) => {
          const users: any[] = item.extracted_data || [];
          const isStale = Boolean(item.metadata?.is_stale);
          return (
            <div
              key={String(item.id)}
              className="bg-white border border-slate-200 rounded-lg p-4 flex flex-col md:flex-row md:items-center justify-between gap-4"
            >
              <div className="space-y-1.5">
                <div className="font-semibold text-slate-900 flex flex-wrap items-center gap-2">
                  <span>{item.system_name || "Disconnected App"}</span>
                  <span className="text-xs font-medium px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                    {users.length} users extracted
                  </span>
                  {isStale && (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded bg-amber-100 text-amber-900">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      Stale Screenshot Date
                    </span>
                  )}
                  {item.evidence_url && /^https?:\/\//i.test(String(item.evidence_url)) && (
                    <a
                      href={item.evidence_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-enterprise-teal hover:underline font-normal"
                    >
                      Source <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
                <div className="text-xs text-slate-600">
                  Preview:{" "}
                  {users
                    .slice(0, 5)
                    .map((u) => `${u.email || u.Email} (${u.role || "User"})`)
                    .join(", ")}
                  {users.length > 5 ? ` +${users.length - 5} more` : ""}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Button
                  size="sm"
                  className="bg-enterprise-teal hover:bg-enterprise-teal/90"
                  onClick={() => approveMut.mutate(item.id)}
                  disabled={approveMut.isPending}
                >
                  <CheckCircle2 className="w-4 h-4 mr-1" />
                  Approve & Import
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => rejectMut.mutate(item.id)}
                  disabled={rejectMut.isPending}
                >
                  <XCircle className="w-4 h-4 mr-1 text-red-600" />
                  Reject
                </Button>
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
};
