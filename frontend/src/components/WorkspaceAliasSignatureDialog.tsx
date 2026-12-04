import { useEffect, useState } from "react";
import { MailPlus, Plus, RefreshCw, Save, Sparkles, Trash2 } from "lucide-react";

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
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/hooks/use-toast";
import { systemService } from "@/services/systemService";

interface WorkspaceAliasSignatureDialogProps {
  system: any | null;
  onClose: () => void;
}

const DEFAULT_HTML = `<div style="font-family: Arial, sans-serif; font-size: 13px; color: #1e293b;">
  <strong style="color: #0f172a;">{{full_name}}</strong><br/>
  <span>{{title}} &bull; {{department}}</span><br/>
  <a href="mailto:{{alias_email}}" style="color: #0d9488; text-decoration: none;">{{alias_email}}</a>
</div>`;

export const WorkspaceAliasSignatureDialog = ({
  system,
  onClose,
}: WorkspaceAliasSignatureDialogProps) => {
  const { toast } = useToast();
  const [activeTab, setActiveTab] = useState<"alias" | "signature">("alias");
  const [primaryEmail, setPrimaryEmail] = useState("jordan.lee@steekasecurity.demo");
  const [aliasEmail, setAliasEmail] = useState("press@steekasecurity.demo");
  const [liveAliases, setLiveAliases] = useState<string[]>([]);
  const [aliasPreview, setAliasPreview] = useState<any | null>(null);

  const [signatureHtml, setSignatureHtml] = useState(DEFAULT_HTML);
  const [displayName, setDisplayName] = useState("");
  const [makeDefault, setMakeDefault] = useState(false);
  const [managedAliases, setManagedAliases] = useState<any[]>([]);
  const [stubResult, setStubResult] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!system?.id) return;
    setStubResult(null);
    setAliasPreview(null);
    setLiveAliases([]);
    systemService
      .getWorkspaceAliasSignatureState(system.id)
      .then((resp) => {
        if (resp.data?.signature_html_template) {
          setSignatureHtml(resp.data.signature_html_template);
        }
        setManagedAliases(resp.data?.managed_aliases || []);
      })
      .catch(() => {});
  }, [system?.id]);

  const handleLookupAliases = async () => {
    if (!system || !primaryEmail.trim()) return;
    setBusy(true);
    try {
      const resp = await systemService.listWorkspaceAliases(system.id, primaryEmail.trim());
      setLiveAliases(resp.data?.aliases || []);
    } catch (err: any) {
      toast({ title: "Lookup Failed", description: err.message, variant: "destructive" });
    } finally {
      setBusy(false);
    }
  };

  const handleAliasAction = async (action: "add" | "remove", dryRun: boolean, targetAlias?: string) => {
    const chosenAlias = (targetAlias || aliasEmail).trim();
    if (!system || !primaryEmail.trim() || !chosenAlias) return;
    setBusy(true);
    try {
      const resp = await systemService.manageWorkspaceAlias(system.id, {
        action,
        primary_email: primaryEmail.trim(),
        alias_email: chosenAlias,
        dry_run: dryRun,
      });
      setAliasPreview(resp.data);
      if (!dryRun) {
        toast({
          title: action === "add" ? "Google Workspace Alias Added" : "Google Workspace Alias Removed",
          description: `${chosenAlias} (${primaryEmail.trim()})`,
        });
        await handleLookupAliases();
      }
    } catch (err: any) {
      toast({ title: "Alias Operation Failed", description: err.message, variant: "destructive" });
    } finally {
      setBusy(false);
    }
  };

  const handleSaveTemplate = async () => {
    if (!system) return;
    setBusy(true);
    try {
      const resp = await systemService.manageWorkspaceAliasSignature(system.id, {
        action: "save_template",
        signature_html: signatureHtml,
      });
      setSignatureHtml(resp.data?.signature_html_template || signatureHtml);
      toast({
        title: "HTML Signature Template Saved",
        description: "Sanitized template saved for Google Workspace alias provisioning.",
      });
    } catch (err: any) {
      toast({ title: "Save Failed", description: err.message, variant: "destructive" });
    } finally {
      setBusy(false);
    }
  };

  const handleStageStub = async () => {
    if (!system || !primaryEmail.trim() || !aliasEmail.trim()) return;
    setBusy(true);
    try {
      const resp = await systemService.manageWorkspaceAliasSignature(system.id, {
        action: "apply_stub",
        primary_email: primaryEmail.trim(),
        alias_email: aliasEmail.trim(),
        display_name: displayName.trim(),
        signature_html: signatureHtml,
        make_default_send_as: makeDefault,
        dry_run: false,
      });
      setStubResult(resp.data);
      const refreshed = await systemService.getWorkspaceAliasSignatureState(system.id);
      setManagedAliases(refreshed.data?.managed_aliases || []);
      toast({
        title: "Alias & Signature Staged (Stub)",
        description: `Staged ${aliasEmail.trim()} -> ${primaryEmail.trim()}.`,
      });
    } catch (err: any) {
      toast({ title: "Staging Failed", description: err.message, variant: "destructive" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={!!system} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <MailPlus className="w-4 h-4 text-enterprise-teal" />
            Google Workspace Custom Aliases & Signature Machine ({system?.name})
          </DialogTitle>
          <DialogDescription>
            Add or remove live Google Workspace Directory aliases (`users.aliases`) or stage branded HTML Gmail Send-As signatures.
          </DialogDescription>
        </DialogHeader>

        <div className="flex gap-2 border-b border-slate-200 pb-2">
          <Button
            type="button"
            size="sm"
            variant={activeTab === "alias" ? "default" : "outline"}
            onClick={() => setActiveTab("alias")}
          >
            Custom Add Workspace Alias (Live)
          </Button>
          <Button
            type="button"
            size="sm"
            variant={activeTab === "signature" ? "default" : "outline"}
            onClick={() => setActiveTab("signature")}
          >
            HTML Signature & Send-As (Stub)
          </Button>
        </div>

        <div className="grid md:grid-cols-2 gap-3">
          <div>
            <Label>Primary Workspace Account</Label>
            <div className="flex gap-2">
              <Input
                placeholder="alice@company.com"
                value={primaryEmail}
                onChange={(e) => setPrimaryEmail(e.target.value)}
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={!primaryEmail.trim() || busy}
                onClick={handleLookupAliases}
              >
                <RefreshCw className="w-3.5 h-3.5 mr-1" />
                Aliases
              </Button>
            </div>
          </div>
          <div>
            <Label>Custom Google Alias</Label>
            <Input
              placeholder="press@company.com or a.smith@brand2.com"
              value={aliasEmail}
              onChange={(e) => setAliasEmail(e.target.value)}
            />
          </div>
        </div>

        {activeTab === "alias" ? (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={!primaryEmail.trim() || !aliasEmail.trim() || busy}
                onClick={() => handleAliasAction("add", true)}
              >
                Dry-Run Preview
              </Button>
              <Button
                type="button"
                disabled={!primaryEmail.trim() || !aliasEmail.trim() || busy}
                onClick={() => handleAliasAction("add", false)}
                className="bg-enterprise-teal hover:bg-enterprise-teal/90"
              >
                <Plus className="w-4 h-4 mr-1.5" />
                Add Custom Alias
              </Button>
            </div>

            {aliasPreview && (
              <pre className="bg-slate-900 text-emerald-300 rounded p-3 text-xs overflow-x-auto">
                {JSON.stringify(aliasPreview, null, 2)}
              </pre>
            )}

            <div className="border border-slate-200 rounded p-3 space-y-2 text-xs">
              <div className="font-semibold text-slate-800">
                Current Aliases on {primaryEmail.trim() || "Selected User"} ({liveAliases.length})
              </div>
              {liveAliases.length === 0 ? (
                <div className="text-slate-500">
                  Enter a primary email and click Aliases to view active Google Directory aliases.
                </div>
              ) : (
                liveAliases.map((al) => (
                  <div key={al} className="flex items-center justify-between bg-slate-50 px-2.5 py-1.5 rounded">
                    <span className="font-mono text-slate-800">{al}</span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="h-6 px-2 text-red-600 hover:text-red-700"
                      disabled={busy}
                      onClick={() => handleAliasAction("remove", false, al)}
                    >
                      <Trash2 className="w-3 h-3 mr-1" />
                      Remove
                    </Button>
                  </div>
                ))
              )}
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="grid md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label>HTML Signature Template (Sanitized)</Label>
                  <Button type="button" variant="outline" size="sm" disabled={busy} onClick={handleSaveTemplate}>
                    <Save className="w-3 h-3 mr-1" />
                    Save Template
                  </Button>
                </div>
                <Textarea
                  rows={7}
                  className="font-mono text-xs"
                  value={signatureHtml}
                  onChange={(e) => setSignatureHtml(e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label>Sandboxed HTML Signature Preview</Label>
                <iframe
                  title="Signature Preview"
                  sandbox=""
                  srcDoc={stubResult?.rendered_signature_html || signatureHtml}
                  className="w-full h-40 border border-slate-200 rounded bg-white"
                />
              </div>
            </div>

            <div>
              <Label>Send-As Display Name</Label>
              <Input
                placeholder="Alex Rivera (Brand Two)"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={makeDefault}
                onChange={(e) => setMakeDefault(e.target.checked)}
              />
              Set alias as default Gmail Send-As address when Domain-Wide Delegation is enabled
            </label>

            <Button
              type="button"
              disabled={!primaryEmail.trim() || !aliasEmail.trim() || busy}
              onClick={handleStageStub}
              className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
            >
              <Sparkles className="w-4 h-4 mr-2" />
              Stage Alias & HTML Signature on Primary Account (Stub)
            </Button>

            {managedAliases.length > 0 && (
              <div className="border border-slate-200 rounded p-3 space-y-1.5 text-xs">
                <div className="font-semibold text-slate-800">
                  Staged Signature Stubs ({managedAliases.length})
                </div>
                {managedAliases.slice(0, 5).map((item, idx) => (
                  <div key={idx} className="flex justify-between text-slate-600">
                    <span>
                      <strong>{item.alias_email}</strong> &rarr; {item.primary_email}
                    </span>
                    <span className="px-2 py-0.5 bg-amber-50 text-amber-800 rounded">{item.status}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
