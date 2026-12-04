import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Lock, Save } from "lucide-react";

import { GlobalPolicyManager } from "@/components/GlobalPolicyManager";
import { Layout } from "@/components/Layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { WebhookConfiguration } from "@/components/WebhookConfiguration";
import { usePermission } from "@/contexts/PermissionContext";
import { useToast } from "@/hooks/use-toast";
import { userService } from "@/services/userService";

const Settings = () => {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const canManageSettings = usePermission("settings.manage");

  const { data: orgsResp } = useQuery({
    queryKey: ["organizations"],
    queryFn: () => userService.getOrganizations(),
  });
  const org = orgsResp?.data?.[0] || null;

  const [orgName, setOrgName] = useState("");
  const [slackChannel, setSlackChannel] = useState("");
  const [teamsChannel, setTeamsChannel] = useState("");

  useEffect(() => {
    if (!org) return;
    setOrgName(org.name || "");
    setSlackChannel(org.slack_notification_channel || "");
    setTeamsChannel(org.teams_notification_channel || "");
  }, [org?.id, org?.name, org?.slack_notification_channel, org?.teams_notification_channel]);

  const saveOrgMut = useMutation({
    mutationFn: () =>
      userService.updateOrganization(String(org!.id), {
        name: orgName.trim(),
        slack_notification_channel: slackChannel.trim() || null,
        teams_notification_channel: teamsChannel.trim() || null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["organizations"] });
      toast({
        title: "Organization Settings Saved",
        description: "Default Slack and Teams governance notification channels updated.",
      });
    },
    onError: (err: Error) => {
      toast({ title: "Save Failed", description: err.message, variant: "destructive" });
    },
  });

  return (
    <Layout>
      <div className="min-h-full bg-slate-50">
        <div className="max-w-7xl mx-auto px-6 py-8 space-y-8">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-3xl font-bold text-slate-900 mb-1">
                Policies, Organization & Alert Webhooks
              </h1>
              <p className="text-slate-600 text-sm">
                Manage default ChatOps notification channels, Day-1 onboarding rules, instant offboarding cutoffs, and outbound SIEM/Slack webhooks.
              </p>
            </div>
            {!canManageSettings && (
              <span className="inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full bg-slate-200 text-slate-700">
                <Lock className="w-3.5 h-3.5" />
                Read-Only Analyst View
              </span>
            )}
          </div>

          {org && (
            <Card className="border-slate-200">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-lg">
                  <Building2 className="w-5 h-5 text-enterprise-teal" />
                  <span>Organization & ChatOps Routing</span>
                </CardTitle>
                <CardDescription>
                  Configure where Ohlad posts JIT access approval requests, campaign completion summaries, and security drift alerts.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div>
                    <Label htmlFor="org-name-input">Organization Name</Label>
                    <Input
                      id="org-name-input"
                      value={orgName}
                      disabled={!canManageSettings}
                      onChange={(e) => setOrgName(e.target.value)}
                    />
                  </div>
                  <div>
                    <Label htmlFor="org-slack-channel">Default Slack Channel / ID</Label>
                    <Input
                      id="org-slack-channel"
                      placeholder="#security-alerts or C01234567"
                      value={slackChannel}
                      disabled={!canManageSettings}
                      onChange={(e) => setSlackChannel(e.target.value)}
                    />
                  </div>
                  <div>
                    <Label htmlFor="org-teams-channel">Microsoft Teams Channel / Webhook</Label>
                    <Input
                      id="org-teams-channel"
                      placeholder="Security Operations"
                      value={teamsChannel}
                      disabled={!canManageSettings}
                      onChange={(e) => setTeamsChannel(e.target.value)}
                    />
                  </div>
                </div>
                {canManageSettings && (
                  <div className="flex justify-end">
                    <Button
                      onClick={() => saveOrgMut.mutate()}
                      disabled={!orgName.trim() || saveOrgMut.isPending}
                      className="bg-enterprise-teal hover:bg-enterprise-teal/90"
                    >
                      <Save className="w-4 h-4 mr-1.5" />
                      {saveOrgMut.isPending ? "Saving..." : "Save Organization Settings"}
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          <GlobalPolicyManager />
          <WebhookConfiguration />
        </div>
      </div>
    </Layout>
  );
};

export default Settings;
