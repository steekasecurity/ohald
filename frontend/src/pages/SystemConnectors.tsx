import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Copy,
  Edit3,
  EyeOff,
  FileSpreadsheet,
  KeyRound,
  MailPlus,
  MessageSquare,
  PhoneCall,
  Play,
  Plus,
  Radio,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
  XCircle,
  Zap,
} from "lucide-react";

import { IdentityWebhookDialog } from "@/components/IdentityWebhookDialog";
import { Layout } from "@/components/Layout";
import { SalesforceCloneDialog } from "@/components/SalesforceCloneDialog";
import { SlackVerificationQueueCard } from "@/components/SlackVerificationQueueCard";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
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
import { Textarea } from "@/components/ui/textarea";
import { WorkspaceAliasSignatureDialog } from "@/components/WorkspaceAliasSignatureDialog";
import { ZoomPhoneDialog } from "@/components/ZoomPhoneDialog";
import { usePermission } from "@/contexts/PermissionContext";
import { useToast } from "@/hooks/use-toast";
import { useSystemsApi } from "@/hooks/useSystemsApi";
import { systemService } from "@/services/systemService";

const CONNECTOR_TEMPLATES: Record<string, { creds: string; config: string; hint: string }> = {
  GOOGLE_WORKSPACE: {
    creds: '{\n  "service_account_json": {},\n  "webhook_secret": "gws_push_token"\n}',
    config: '{\n  "subject_email": "admin@company.com",\n  "provisioning_strategy": "direct"\n}',
    hint: "Requires Admin SDK Directory User + Group Read/Write scopes via Domain-Wide Delegation.",
  },
  AZURE_AD: {
    creds: '{\n  "tenant_id": "...",\n  "client_id": "...",\n  "client_secret": "..."\n}',
    config: '{\n  "provisioning_strategy": "direct"\n}',
    hint: "Requires Microsoft Graph User.ReadWrite.All and Directory.Read.All application permissions.",
  },
  GITHUB: {
    creds: '{\n  "personal_access_token": "ghp_..."\n}',
    config: '{\n  "org_name": "your-github-org"\n}',
    hint: "Requires GitHub Organization read:org and admin:org scopes.",
  },
  GITLAB: {
    creds: '{\n  "private_token": "glpat-..."\n}',
    config: '{\n  "group_id": "my-org-group",\n  "api_url": "https://gitlab.com/api/v4"\n}',
    hint: "Requires Group Owner/Maintainer token with api scope.",
  },
  SALESFORCE: {
    creds: '{\n  "instance_url": "https://your-org.my.salesforce.com",\n  "access_token": "..."\n}',
    config: '{\n  "username_suffix": ".prod",\n  "discover_extended_entitlements": true\n}',
    hint: "Supports reference user discovery and Day-1 profile/PermSet cloning (`clone:email`).",
  },
  SLACK: {
    creds: '{\n  "bot_token": "xoxb-...",\n  "admin_token": "xoxp-..."\n}',
    config: '{\n  "workspace_domain": "your-org"\n}',
    hint: "Requires users:read, users:read.email, chat:write, and SCIM token for deprovisioning.",
  },
  ZOOM: {
    creds: '{\n  "access_token": "..."\n}',
    config: '{\n  "auto_assign_zoom_phone": true,\n  "preferred_area_code": "+1415",\n  "sync_zoom_phone": true\n}',
    hint: "Requires Server-to-Server OAuth with user:write:admin and phone:write:admin scopes.",
  },
  AWS: {
    creds: '{\n  "access_key_id": "AKIA...",\n  "secret_access_key": "..."\n}',
    config: '{\n  "region": "us-east-1",\n  "identity_store_id": "d-..."\n}',
    hint: "Supports IAM Identity Center and IAM user inventory.",
  },
  GCP: {
    creds: '{\n  "service_account_json": {}\n}',
    config: '{\n  "organization_id": "123456789"\n}',
    hint: "Requires Cloud Asset Viewer and Security Reviewer IAM roles.",
  },
  ATLASSIAN: {
    creds: '{\n  "admin_api_key": "atlassian_org_admin_api_key"\n}',
    config: '{\n  "org_id": "atlassian-org-uuid",\n  "provisioning_strategy": "direct"\n}',
    hint: "Atlassian Organization Admin API key for Jira & Confluence user lifecycle.",
  },
  JIRA: {
    creds: '{\n  "email": "svc@company.com",\n  "api_token": "..."\n}',
    config: '{\n  "base_url": "https://your-org.atlassian.net",\n  "project_key": "SEC"\n}',
    hint: "Creates and reconciles ITSM remediation tickets automatically.",
  },
  GONG: {
    creds: '{\n  "access_key": "gong_access_key",\n  "access_key_secret": "gong_secret"\n}',
    config: '{\n  "sync_workspaces": true\n}',
    hint: "Gong Technical API key pair (+ optional SCIM bearer token).",
  },
  CLAUDE: {
    creds: '{\n  "admin_api_key": "sk-ant-admin01-..."\n}',
    config: '{\n  "anthropic_version": "2023-06-01"\n}',
    hint: "Anthropic Organization Admin API key for Claude Enterprise seat governance.",
  },
  HEYMARKET: {
    creds: '{\n  "secret_id": "hm_secret_id",\n  "secret_key": "hm_secret_key_for_jwt"\n}',
    config: '{\n  "default_inbox_ids": [42]\n}',
    hint: "Heymarket Enterprise Admin API credentials.",
  },
  CHILIPIPER: {
    creds: '{\n  "api_token": "cp_edge_bearer_token"\n}',
    config: '{\n  "default_workspace_id": "ws_id",\n  "default_team_id": "team_id"\n}',
    hint: "Chili Piper Fire / Demand API bearer token.",
  },
  HRIS_CSV: {
    creds: "{}",
    config: '{\n  "preset": "rippling"\n}',
    hint: "HRIS Source-of-Truth roster via Rippling, Workday, or BambooHR CSV imports.",
  },
  DISCONNECTED: {
    creds: "{}",
    config: "{}",
    hint: "No API needed. Assign a Slack owner or upload CSV/text user rosters for periodic access reviews.",
  },
};

const SystemConnectors = () => {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const canManageSystems = usePermission("system.manage");

  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isStudioOpen, setIsStudioOpen] = useState(false);
  const [studioMode, setStudioMode] = useState<"rest" | "disconnected" | "builtin">("rest");
  const [isCsvOpen, setIsCsvOpen] = useState(false);
  const [editingSystem, setEditingSystem] = useState<any | null>(null);
  const [manualRosterSystem, setManualRosterSystem] = useState<any | null>(null);
  const [webhookSystem, setWebhookSystem] = useState<any | null>(null);
  const [sfCloneSystem, setSfCloneSystem] = useState<any | null>(null);
  const [zoomPhoneSystem, setZoomPhoneSystem] = useState<any | null>(null);
  const [gwsSignatureSystem, setGwsSignatureSystem] = useState<any | null>(null);
  const [jmlFilter, setJmlFilter] = useState<"ACTIONABLE" | "ALL">("ALL");

  const [newName, setNewName] = useState("");
  const [newConnectorType, setNewConnectorType] = useState("GOOGLE_WORKSPACE");
  const [newIsTruth, setNewIsTruth] = useState(false);
  const [newCredsJson, setNewCredsJson] = useState(CONNECTOR_TEMPLATES.GOOGLE_WORKSPACE.creds);
  const [newConfigJson, setNewConfigJson] = useState(CONNECTOR_TEMPLATES.GOOGLE_WORKSPACE.config);
  const [newOwnerEmail, setNewOwnerEmail] = useState("");
  const [newOwnerSlackId, setNewOwnerSlackId] = useState("");

  const [discName, setDiscName] = useState("");
  const [discOwnerEmail, setDiscOwnerEmail] = useState("");
  const [discOwnerSlackId, setDiscOwnerSlackId] = useState("");
  const [discInitialUsers, setDiscInitialUsers] = useState("");
  const [discAutoApprove, setDiscAutoApprove] = useState(false);

  const [manualRosterText, setManualRosterText] = useState(
    "email,name,role\nalex.owner@company.com,Alex Owner,Admin\nsam.member@company.com,Sam Member,User"
  );
  const [manualRosterFile, setManualRosterFile] = useState<File | null>(null);
  const [manualAutoApprove, setManualAutoApprove] = useState(false);

  const [editName, setEditName] = useState("");
  const [editIsTruth, setEditIsTruth] = useState(false);
  const [editOwnerEmail, setEditOwnerEmail] = useState("");
  const [editOwnerSlackId, setEditOwnerSlackId] = useState("");
  const [editConfigJson, setEditConfigJson] = useState("{}");
  const [editCredsJson, setEditCredsJson] = useState("");

  const [studioName, setStudioName] = useState("");
  const [studioBaseUrl, setStudioBaseUrl] = useState("https://api.example.com");
  const [studioAuthType, setStudioAuthType] = useState("bearer");
  const [studioToken, setStudioToken] = useState("");
  const [studioHeaderName, setStudioHeaderName] = useState("X-API-Key");
  const [studioBasicUser, setStudioBasicUser] = useState("");
  const [studioBasicPass, setStudioBasicPass] = useState("");
  const [studioTokenUrl, setStudioTokenUrl] = useState("");
  const [studioClientId, setStudioClientId] = useState("");
  const [studioClientSecret, setStudioClientSecret] = useState("");
  const [studioScope, setStudioScope] = useState("");
  const [studioSpec, setStudioSpec] = useState("");
  const [studioSampleJson, setStudioSampleJson] = useState(
    '{"users": [{"id": "u_1", "email": "alice@corp.example", "name": "Alice", "role": "Member"}]}'
  );
  const [generatedBundle, setGeneratedBundle] = useState<any>(null);
  const [editableManifestText, setEditableManifestText] = useState("");
  const [previewResult, setPreviewResult] = useState<any>(null);

  const [csvTargetSystemId, setCsvTargetSystemId] = useState("");
  const [csvPreset, setCsvPreset] = useState("rippling");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvText, setCsvText] = useState(
    "Work Email,Full Name,Department,Job Title,Employment Status\n"
  );
  const [csvSummary, setCsvSummary] = useState<any>(null);

  const {
    useGetSystems,
    useCreateSystem,
    useUpdateSystem,
    useDeleteSystem,
    useSyncSystem,
    useTestConnection,
    useGenerateConnector,
    usePreviewConnector,
    useImportHrisCsv,
    useGetLifecycleActions,
    useApproveLifecycleAction,
    useExecuteLifecycleAction,
    useRejectLifecycleAction,
    useSimulateIdentityWebhook,
    useReconcileLifecycleTickets,
    useCloneSalesforceUser,
    useAssignZoomPhone,
    useSubmitManualEvidence,
  } = useSystemsApi();

  const { data: systemsResponse, isLoading, error } = useGetSystems();
  const { data: typesResponse } = useQuery({
    queryKey: ["system-types"],
    queryFn: () => systemService.getSystemTypes(),
  });
  const { data: lifecycleResponse } = useGetLifecycleActions();
  const { data: discoveredResponse } = useQuery({
    queryKey: ["discovered-systems"],
    queryFn: () => systemService.getDiscoveredSystems(),
  });

  const createMutation = useCreateSystem();
  const updateMutation = useUpdateSystem();
  const deleteMutation = useDeleteSystem();
  const syncMutation = useSyncSystem();
  const testMutation = useTestConnection();
  const generateMutation = useGenerateConnector();
  const previewMutation = usePreviewConnector();
  const importCsvMutation = useImportHrisCsv();
  const approveLifecycleMutation = useApproveLifecycleAction();
  const executeLifecycleMutation = useExecuteLifecycleAction();
  const rejectLifecycleMutation = useRejectLifecycleAction();
  const simulateWebhookMutation = useSimulateIdentityWebhook();
  const reconcileTicketsMutation = useReconcileLifecycleTickets();
  const cloneSfMutation = useCloneSalesforceUser();
  const assignZoomPhoneMutation = useAssignZoomPhone();
  const submitEvidenceMutation = useSubmitManualEvidence();

  const ignoreDiscoveredMut = useMutation({
    mutationFn: (id: string | number) => systemService.ignoreDiscoveredSystem(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["discovered-systems"] });
      toast({ title: "Shadow App Ignored", description: "Removed from unmanaged discovery queue." });
    },
  });

  const systems: any[] = systemsResponse?.data || [];
  const connectorTypes: any[] = typesResponse?.data || [];
  const lifecycleActions = lifecycleResponse?.data || [];
  const discoveredSystems: any[] = (discoveredResponse?.data || []).filter(
    (d: any) => ["PENDING", "UNMANAGED"].includes(String(d.status || "").toUpperCase())
  );

  useEffect(() => {
    if (!csvTargetSystemId && systems.length > 0) {
      const hris = systems.find(
        (s) =>
          Boolean(s.is_system_of_truth ?? s.isSystemOfTruth) ||
          String(s.connector_type || "").toUpperCase() === "HRIS_CSV"
      );
      if (hris) setCsvTargetSystemId(String(hris.id));
    }
  }, [systems, csvTargetSystemId]);

  const handleSelectConnectorType = (value: string) => {
    setNewConnectorType(value);
    const tpl = CONNECTOR_TEMPLATES[value];
    if (tpl) {
      setNewCredsJson(tpl.creds);
      setNewConfigJson(tpl.config);
    } else {
      setNewCredsJson("{}");
      setNewConfigJson("{}");
    }
  };

  const buildStudioAuthAndCreds = () => {
    const authConfig: Record<string, any> = { type: studioAuthType };
    const credentials: Record<string, any> = {};

    if (studioAuthType === "bearer") {
      if (studioToken) credentials.api_token = studioToken;
    } else if (studioAuthType === "api_key_header") {
      authConfig.header_name = studioHeaderName || "X-API-Key";
      authConfig.token_field = "api_key";
      if (studioToken) credentials.api_key = studioToken;
    } else if (studioAuthType === "basic") {
      if (studioBasicUser) credentials.username = studioBasicUser;
      if (studioBasicPass) credentials.password = studioBasicPass;
    } else if (studioAuthType === "oauth2_client_credentials") {
      if (studioTokenUrl) authConfig.token_url = studioTokenUrl;
      if (studioScope) authConfig.scope = studioScope;
      if (studioClientId) credentials.client_id = studioClientId;
      if (studioClientSecret) credentials.client_secret = studioClientSecret;
    }
    return { authConfig, credentials };
  };

  const handleSaveNewSystem = () => {
    if (newConnectorType === "DISCONNECTED" && !newOwnerEmail.trim() && !newOwnerSlackId.trim()) {
      toast({
        title: "Slack Owner Required",
        description: "Enter an App Owner Email or Slack Channel/Member ID for disconnected reviews.",
        variant: "destructive",
      });
      return;
    }
    let parsedConfig = {};
    try {
      parsedConfig = newConnectorType === "DISCONNECTED" ? {} : JSON.parse(newConfigJson || "{}");
      if (newConnectorType !== "DISCONNECTED" && newCredsJson && newCredsJson.trim()) {
        JSON.parse(newCredsJson);
      }
    } catch {
      toast({
        title: "Invalid JSON",
        description: "Check that Credentials JSON and Config JSON are valid JSON objects.",
        variant: "destructive",
      });
      return;
    }
    const resolvedType =
      newConnectorType === "HRIS_CSV"
        ? "HRIS"
        : newConnectorType === "JIRA" || newConnectorType === "SERVICENOW"
        ? "TICKETING"
        : "SAAS";

    createMutation.mutate(
      {
        name: newName.trim(),
        type: resolvedType,
        connector_type: newConnectorType,
        status: "ACTIVE",
        is_system_of_truth: newIsTruth,
        credentials: newConnectorType === "DISCONNECTED" ? "{}" : newCredsJson || "{}",
        config: parsedConfig,
        ...(newOwnerEmail.trim() ? { system_owner_email: newOwnerEmail.trim() } : {}),
        ...(newOwnerSlackId.trim() ? { system_owner_slack_id: newOwnerSlackId.trim() } : {}),
      },
      {
        onSuccess: () => {
          setIsAddOpen(false);
          setIsStudioOpen(false);
          setNewName("");
          setNewOwnerEmail("");
          setNewOwnerSlackId("");
        },
      }
    );
  };

  const handleCreateDisconnectedStudio = () => {
    if (!discName.trim()) return;
    if (!discOwnerEmail.trim() && !discOwnerSlackId.trim()) {
      toast({
        title: "Assign an App Owner",
        description: "Provide an App Owner Email or Slack Channel/Member ID so Ohlad knows who owns this app.",
        variant: "destructive",
      });
      return;
    }
    createMutation.mutate(
      {
        name: discName.trim(),
        type: "SAAS",
        connector_type: "DISCONNECTED",
        status: "ACTIVE",
        is_system_of_truth: false,
        credentials: "{}",
        config: {},
        ...(discOwnerEmail.trim() ? { system_owner_email: discOwnerEmail.trim() } : {}),
        ...(discOwnerSlackId.trim() ? { system_owner_slack_id: discOwnerSlackId.trim() } : {}),
      },
      {
        onSuccess: (resp) => {
          const createdId = resp.data?.id;
          const initialText = discInitialUsers.trim();
          if (createdId && initialText) {
            const isCsv = initialText.includes(",") && initialText.toLowerCase().includes("email");
            submitEvidenceMutation.mutate({
              systemId: createdId,
              ...(isCsv ? { csv_text: initialText } : { users_text: initialText }),
              auto_approve: discAutoApprove,
            });
          }
          queryClient.invalidateQueries({ queryKey: ["slack-verifications"] });
          setDiscName("");
          setDiscOwnerEmail("");
          setDiscOwnerSlackId("");
          setDiscInitialUsers("");
          setIsStudioOpen(false);
        },
      }
    );
  };

  const openEditDialog = (system: any) => {
    setEditingSystem(system);
    setEditName(system.name || "");
    setEditIsTruth(Boolean(system.is_system_of_truth ?? system.isSystemOfTruth));
    setEditOwnerEmail(system.system_owner_email || "");
    setEditOwnerSlackId(system.system_owner_slack_id || "");
    setEditConfigJson(JSON.stringify(system.config || {}, null, 2));
    setEditCredsJson("");
  };

  const handleSaveEditSystem = () => {
    if (!editingSystem) return;
    let parsedConfig = editingSystem.config || {};
    try {
      parsedConfig = JSON.parse(editConfigJson || "{}");
      if (editCredsJson.trim()) {
        JSON.parse(editCredsJson.trim());
      }
    } catch {
      toast({
        title: "Invalid JSON",
        description: "Config or Credentials JSON has a syntax error. Fix it before saving.",
        variant: "destructive",
      });
      return;
    }
    const payload: Record<string, any> = {
      name: editName.trim(),
      is_system_of_truth: editIsTruth,
      system_owner_email: editOwnerEmail.trim() || null,
      system_owner_slack_id: editOwnerSlackId.trim() || null,
      config: parsedConfig,
    };
    if (editCredsJson.trim()) {
      payload.credentials = editCredsJson.trim();
    }
    updateMutation.mutate(
      { id: String(editingSystem.id), data: payload },
      { onSuccess: () => setEditingSystem(null) }
    );
  };

  const handleStudioGenerate = (activateImmediately: boolean) => {
    if (activateImmediately && editableManifestText.trim()) {
      try {
        const editedManifest = JSON.parse(editableManifestText);
        const { credentials } = buildStudioAuthAndCreds();
        createMutation.mutate(
          {
            name: studioName.trim(),
            type: "SAAS",
            connector_type: "CUSTOM_REST",
            status: "ACTIVE",
            credentials: JSON.stringify(credentials || {}),
            config: { connector_manifest: editedManifest },
          },
          {
            onSuccess: () => {
              setIsStudioOpen(false);
              setGeneratedBundle(null);
              setEditableManifestText("");
            },
          }
        );
        return;
      } catch {
        toast({
          title: "Invalid Manifest JSON",
          description: "Fix JSON syntax in the edited manifest before activating.",
          variant: "destructive",
        });
        return;
      }
    }

    let parsedSample: any = undefined;
    try {
      parsedSample = studioSampleJson ? JSON.parse(studioSampleJson) : undefined;
    } catch {
      parsedSample = undefined;
    }
    let parsedSpec: any = studioSpec || undefined;
    if (studioSpec && studioSpec.trim().startsWith("{")) {
      try {
        parsedSpec = JSON.parse(studioSpec);
      } catch {
        parsedSpec = studioSpec;
      }
    }
    const { authConfig, credentials } = buildStudioAuthAndCreds();

    generateMutation.mutate(
      {
        system_name: studioName,
        base_url: studioBaseUrl,
        auth_type: studioAuthType,
        auth_config: authConfig,
        openapi_spec: parsedSpec,
        sample_user_json: parsedSample,
        create_system: activateImmediately,
        credentials,
      },
      {
        onSuccess: (resp) => {
          setGeneratedBundle(resp.data);
          setEditableManifestText(JSON.stringify(resp.data?.manifest || {}, null, 2));
          if (activateImmediately) {
            setIsStudioOpen(false);
          }
        },
      }
    );
  };

  const handleStudioPreview = () => {
    let manifestObj = generatedBundle?.manifest;
    if (editableManifestText.trim()) {
      try {
        manifestObj = JSON.parse(editableManifestText);
      } catch {
        toast({
          title: "Invalid Manifest JSON",
          description: "Could not parse edited manifest JSON.",
          variant: "destructive",
        });
        return;
      }
    }
    if (!manifestObj) return;
    const { credentials } = buildStudioAuthAndCreds();
    previewMutation.mutate(
      { manifest: manifestObj, credentials },
      { onSuccess: (resp) => setPreviewResult(resp.data) }
    );
  };

  const handleImportCsv = () => {
    if (!csvTargetSystemId) return;
    importCsvMutation.mutate(
      {
        systemId: csvTargetSystemId,
        ...(csvFile ? { file: csvFile } : { csv_text: csvText }),
        preset: csvPreset,
      },
      { onSuccess: (resp) => setCsvSummary(resp.data) }
    );
  };

  const handleManualRosterSubmit = () => {
    if (!manualRosterSystem) return;
    const trimmed = manualRosterText.trim();
    const looksCsv = trimmed.includes(",") && trimmed.toLowerCase().includes("email");
    submitEvidenceMutation.mutate(
      {
        systemId: manualRosterSystem.id,
        ...(manualRosterFile
          ? { file: manualRosterFile }
          : looksCsv
          ? { csv_text: trimmed }
          : { users_text: trimmed }),
        auto_approve: manualAutoApprove,
      },
      {
        onSuccess: () => {
          queryClient.invalidateQueries({ queryKey: ["slack-verifications"] });
          setManualRosterSystem(null);
          setManualRosterFile(null);
        },
      }
    );
  };

  const visibleLifecycleActions = lifecycleActions.filter((act) => {
    if (jmlFilter === "ALL") return true;
    return [
      "PENDING_APPROVAL",
      "DRY_RUN_PLANNED",
      "PLANNED_DRY_RUN",
      "LOCKED_BY_GUARDRAIL",
      "APPROVED",
    ].includes(act.status);
  });

  if (isLoading) {
    return (
      <Layout>
        <div className="flex justify-center items-center h-64">
          <RefreshCw className="w-8 h-8 animate-spin text-enterprise-teal" />
        </div>
      </Layout>
    );
  }

  if (error) {
    return (
      <Layout>
        <div className="p-8 text-center text-red-600">
          Error loading systems: {(error as Error).message}
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="min-h-full bg-slate-50">
        <div className="max-w-7xl mx-auto px-6 py-8 space-y-8">
          <div className="flex flex-wrap justify-between items-center gap-4">
            <div>
              <h1 className="text-3xl font-bold text-slate-900 mb-1">
                System Connectors & JML Provisioning
              </h1>
              <p className="text-slate-600 text-sm">
                Onboard built-in SaaS/cloud connectors, generate custom REST connectors, or set up Slack-reviewed disconnected apps with zero employee friction.
              </p>
            </div>

            {canManageSystems && (
              <div className="flex flex-wrap gap-2">
                <Dialog open={isCsvOpen} onOpenChange={setIsCsvOpen}>
                  <DialogTrigger asChild>
                    <Button variant="outline">
                      <FileSpreadsheet className="w-4 h-4 mr-2" />
                      Import HRIS CSV
                    </Button>
                  </DialogTrigger>
                  <DialogContent className="max-w-2xl">
                    <DialogHeader>
                      <DialogTitle>Import HRIS Source-of-Truth CSV (Rippling / Workday / BambooHR)</DialogTitle>
                      <DialogDescription>
                        Upload a `.csv` export or paste rows below to reconcile Joiners, Movers, and Leavers and evaluate JML policies.
                      </DialogDescription>
                    </DialogHeader>
                    <div className="space-y-4">
                      <div className="grid grid-cols-2 gap-4">
                        <div>
                          <Label>HRIS System</Label>
                          <Select value={csvTargetSystemId} onValueChange={setCsvTargetSystemId}>
                            <SelectTrigger>
                              <SelectValue placeholder="Select HRIS system" />
                            </SelectTrigger>
                            <SelectContent>
                              {systems.map((s) => (
                                <SelectItem key={String(s.id)} value={String(s.id)}>
                                  {s.name}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        </div>
                        <div>
                          <Label>Vendor Preset</Label>
                          <Select value={csvPreset} onValueChange={setCsvPreset}>
                            <SelectTrigger>
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="rippling">Rippling (Default)</SelectItem>
                              <SelectItem value="workday">Workday</SelectItem>
                              <SelectItem value="bamboohr">BambooHR</SelectItem>
                            </SelectContent>
                          </Select>
                        </div>
                      </div>
                      <div>
                        <Label htmlFor="hris-csv-file">Upload CSV File (Optional)</Label>
                        <Input
                          id="hris-csv-file"
                          type="file"
                          accept=".csv,text/csv"
                          onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                        />
                      </div>
                      <div>
                        <Label htmlFor="hris-csv-text">Or Paste CSV Rows</Label>
                        <Textarea
                          id="hris-csv-text"
                          rows={5}
                          className="font-mono text-xs"
                          value={csvText}
                          onChange={(e) => setCsvText(e.target.value)}
                        />
                      </div>
                      {csvSummary && (
                        <div className="bg-emerald-50 border border-emerald-200 rounded p-3 text-xs space-y-1">
                          <div className="font-semibold text-emerald-900">
                            Processed {csvSummary.rows_processed ?? csvSummary.imported ?? 0} rows | Joiners:{" "}
                            {typeof csvSummary.joiners === "number"
                              ? csvSummary.joiners
                              : csvSummary.joiners?.length || 0}
                            , Movers:{" "}
                            {typeof csvSummary.movers === "number"
                              ? csvSummary.movers
                              : csvSummary.movers?.length || 0}
                            , Leavers:{" "}
                            {typeof csvSummary.leavers === "number"
                              ? csvSummary.leavers
                              : csvSummary.leavers?.length || 0}{" "}
                            (Actions Queued: {csvSummary.lifecycle_actions_created ?? 0})
                          </div>
                        </div>
                      )}
                      <Button
                        onClick={handleImportCsv}
                        disabled={!csvTargetSystemId || importCsvMutation.isPending}
                        className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
                      >
                        {importCsvMutation.isPending ? "Importing..." : "Run HRIS Import & JML Evaluation"}
                      </Button>
                    </div>
                  </DialogContent>
                </Dialog>

                <Dialog open={isStudioOpen} onOpenChange={setIsStudioOpen}>
                  <DialogTrigger asChild>
                    <Button variant="outline" className="border-enterprise-teal text-enterprise-teal">
                      <Zap className="w-4 h-4 mr-2" />
                      Connector Studio
                    </Button>
                  </DialogTrigger>
                  <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
                    <DialogHeader>
                      <DialogTitle>Connector Studio & Disconnected App Setup</DialogTitle>
                      <DialogDescription>
                        Choose how this application connects: a Slack-reviewed Disconnected App (no API needed), a Custom REST/OpenAPI connector, or one of 21 Built-In connectors.
                      </DialogDescription>
                    </DialogHeader>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 p-1 bg-slate-100 rounded-lg">
                      <button
                        type="button"
                        onClick={() => setStudioMode("disconnected")}
                        className={`px-3 py-2 rounded-md text-xs font-semibold transition-colors ${
                          studioMode === "disconnected"
                            ? "bg-white text-slate-900 shadow-sm"
                            : "text-slate-600 hover:text-slate-900"
                        }`}
                      >
                        Disconnected App (Slack Owner)
                      </button>
                      <button
                        type="button"
                        onClick={() => setStudioMode("rest")}
                        className={`px-3 py-2 rounded-md text-xs font-semibold transition-colors ${
                          studioMode === "rest"
                            ? "bg-white text-slate-900 shadow-sm"
                            : "text-slate-600 hover:text-slate-900"
                        }`}
                      >
                        Custom REST / OpenAPI
                      </button>
                      <button
                        type="button"
                        onClick={() => setStudioMode("builtin")}
                        className={`px-3 py-2 rounded-md text-xs font-semibold transition-colors ${
                          studioMode === "builtin"
                            ? "bg-white text-slate-900 shadow-sm"
                            : "text-slate-600 hover:text-slate-900"
                        }`}
                      >
                        Built-In Connector (21 Vendors)
                      </button>
                    </div>

                    {studioMode === "disconnected" && (
                      <div className="space-y-4 pt-2">
                        <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-xs text-amber-900">
                          <strong>No API or JSON required:</strong> Assign an application owner by email or Slack channel. During reviews, Ohlad messages the owner in Slack for a CSV/screenshot export, or you can paste/upload a user list right here.
                        </div>
                        <div>
                          <Label htmlFor="disc-app-name">Application Name</Label>
                          <Input
                            id="disc-app-name"
                            placeholder="e.g. Figma Billing, Netsuite, or Vendor Portal"
                            value={discName}
                            onChange={(e) => setDiscName(e.target.value)}
                          />
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                          <div>
                            <Label htmlFor="disc-owner-email">App Owner Email (Slack Lookup)</Label>
                            <Input
                              id="disc-owner-email"
                              type="email"
                              placeholder="app.owner@company.com"
                              value={discOwnerEmail}
                              onChange={(e) => setDiscOwnerEmail(e.target.value)}
                            />
                          </div>
                          <div>
                            <Label htmlFor="disc-owner-slack">Slack Channel or Member ID (Optional)</Label>
                            <Input
                              id="disc-owner-slack"
                              placeholder="#access-reviews, C01234567, or U01234567"
                              value={discOwnerSlackId}
                              onChange={(e) => setDiscOwnerSlackId(e.target.value)}
                            />
                          </div>
                        </div>
                        <div>
                          <Label htmlFor="disc-initial-users">
                            Initial User List (Optional: CSV or `email, role` per line)
                          </Label>
                          <Textarea
                            id="disc-initial-users"
                            rows={4}
                            className="font-mono text-xs"
                            placeholder={"email,name,role\njordan.lee@company.com,Jordan Lee,Admin\nmaya.patel@company.com,Maya Patel,Member"}
                            value={discInitialUsers}
                            onChange={(e) => setDiscInitialUsers(e.target.value)}
                          />
                        </div>
                        <label className="flex items-center gap-2 text-xs text-slate-700">
                          <input
                            type="checkbox"
                            checked={discAutoApprove}
                            onChange={(e) => setDiscAutoApprove(e.target.checked)}
                          />
                          Import initial user list immediately (uncheck to stage in the Verification Queue first)
                        </label>
                        <Button
                          type="button"
                          onClick={handleCreateDisconnectedStudio}
                          disabled={!discName.trim() || createMutation.isPending}
                          className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
                        >
                          <MessageSquare className="w-4 h-4 mr-2" />
                          {createMutation.isPending ? "Creating App..." : "Create Disconnected App"}
                        </Button>
                      </div>
                    )}

                    {studioMode === "rest" && (
                      <div className="space-y-4 pt-2">
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                          <div>
                            <Label>SaaS Name</Label>
                            <Input
                              placeholder="e.g. Linear, Datadog"
                              value={studioName}
                              onChange={(e) => setStudioName(e.target.value)}
                            />
                          </div>
                          <div>
                            <Label>HTTPS Base URL</Label>
                            <Input
                              value={studioBaseUrl}
                              onChange={(e) => setStudioBaseUrl(e.target.value)}
                            />
                          </div>
                          <div>
                            <Label>Auth Scheme</Label>
                            <Select value={studioAuthType} onValueChange={setStudioAuthType}>
                              <SelectTrigger>
                                <SelectValue />
                              </SelectTrigger>
                              <SelectContent>
                                <SelectItem value="bearer">Bearer Token</SelectItem>
                                <SelectItem value="api_key_header">Custom API Key Header</SelectItem>
                                <SelectItem value="basic">HTTP Basic</SelectItem>
                                <SelectItem value="oauth2_client_credentials">OAuth2 Client Credentials</SelectItem>
                              </SelectContent>
                            </Select>
                          </div>
                        </div>

                        {studioAuthType === "bearer" && (
                          <div>
                            <Label>Bearer API Token (Encrypted via Fernet at Rest)</Label>
                            <Input
                              type="password"
                              value={studioToken}
                              onChange={(e) => setStudioToken(e.target.value)}
                            />
                          </div>
                        )}

                        {studioAuthType === "api_key_header" && (
                          <div className="grid grid-cols-2 gap-3">
                            <div>
                              <Label>Header Name</Label>
                              <Input
                                placeholder="X-API-Key"
                                value={studioHeaderName}
                                onChange={(e) => setStudioHeaderName(e.target.value)}
                              />
                            </div>
                            <div>
                              <Label>API Key Secret</Label>
                              <Input
                                type="password"
                                value={studioToken}
                                onChange={(e) => setStudioToken(e.target.value)}
                              />
                            </div>
                          </div>
                        )}

                        {studioAuthType === "basic" && (
                          <div className="grid grid-cols-2 gap-3">
                            <div>
                              <Label>Username / Email</Label>
                              <Input
                                value={studioBasicUser}
                                onChange={(e) => setStudioBasicUser(e.target.value)}
                              />
                            </div>
                            <div>
                              <Label>Password / API Token</Label>
                              <Input
                                type="password"
                                value={studioBasicPass}
                                onChange={(e) => setStudioBasicPass(e.target.value)}
                              />
                            </div>
                          </div>
                        )}

                        {studioAuthType === "oauth2_client_credentials" && (
                          <div className="grid grid-cols-2 gap-3">
                            <div>
                              <Label>OAuth2 Token URL (HTTPS)</Label>
                              <Input
                                placeholder="https://auth.vendor.com/oauth/token"
                                value={studioTokenUrl}
                                onChange={(e) => setStudioTokenUrl(e.target.value)}
                              />
                            </div>
                            <div>
                              <Label>Scopes (Optional space-delimited)</Label>
                              <Input
                                placeholder="users:read users:write"
                                value={studioScope}
                                onChange={(e) => setStudioScope(e.target.value)}
                              />
                            </div>
                            <div>
                              <Label>Client ID</Label>
                              <Input
                                value={studioClientId}
                                onChange={(e) => setStudioClientId(e.target.value)}
                              />
                            </div>
                            <div>
                              <Label>Client Secret</Label>
                              <Input
                                type="password"
                                value={studioClientSecret}
                                onChange={(e) => setStudioClientSecret(e.target.value)}
                              />
                            </div>
                          </div>
                        )}

                        <div>
                          <Label>OpenAPI 3.x Spec JSON/YAML (Optional)</Label>
                          <Textarea
                            rows={3}
                            className="font-mono text-xs"
                            placeholder="Paste OpenAPI spec to auto-discover /users, pagination, POST provision, and DELETE revoke endpoints..."
                            value={studioSpec}
                            onChange={(e) => setStudioSpec(e.target.value)}
                          />
                        </div>
                        <div>
                          <Label>Sample User List JSON (Fallback Inference)</Label>
                          <Textarea
                            rows={3}
                            className="font-mono text-xs"
                            value={studioSampleJson}
                            onChange={(e) => setStudioSampleJson(e.target.value)}
                          />
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <Button
                            onClick={() => handleStudioGenerate(false)}
                            disabled={!studioName || generateMutation.isPending}
                            variant="outline"
                            className="flex-1"
                          >
                            Generate Manifest
                          </Button>
                          <Button
                            onClick={handleStudioPreview}
                            disabled={!generatedBundle?.manifest || previewMutation.isPending}
                            variant="outline"
                            className="flex-1"
                          >
                            Live Preview
                          </Button>
                          <Button
                            onClick={() => handleStudioGenerate(true)}
                            disabled={!studioName || generateMutation.isPending || createMutation.isPending}
                            className="flex-1 bg-enterprise-teal hover:bg-enterprise-teal/90"
                          >
                            Generate & Activate
                          </Button>
                        </div>
                        {generatedBundle?.manifest && (
                          <div>
                            <Label className="text-xs">
                              Generated Manifest (Editable: changes are saved when you click Generate & Activate)
                            </Label>
                            <Textarea
                              rows={6}
                              className="font-mono text-xs bg-slate-900 text-emerald-300"
                              value={editableManifestText}
                              onChange={(e) => setEditableManifestText(e.target.value)}
                            />
                          </div>
                        )}
                        {previewResult && (
                          <pre className="bg-blue-50 text-blue-900 p-3 rounded text-xs overflow-x-auto max-h-36">
                            {JSON.stringify(previewResult, null, 2)}
                          </pre>
                        )}
                      </div>
                    )}

                    {studioMode === "builtin" && (
                      <div className="space-y-4 pt-2">
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                          <div>
                            <Label>System Name</Label>
                            <Input
                              placeholder="e.g. GitHub Production Org"
                              value={newName}
                              onChange={(e) => setNewName(e.target.value)}
                            />
                          </div>
                          <div>
                            <Label>Built-In Vendor Connector</Label>
                            <Select value={newConnectorType} onValueChange={handleSelectConnectorType}>
                              <SelectTrigger>
                                <SelectValue />
                              </SelectTrigger>
                              <SelectContent>
                                {connectorTypes.map((item: any) => {
                                  const val = Array.isArray(item) ? item[0] : item;
                                  const label = Array.isArray(item) ? item[1] : item;
                                  return (
                                    <SelectItem key={val} value={val}>
                                      {label}
                                    </SelectItem>
                                  );
                                })}
                              </SelectContent>
                            </Select>
                          </div>
                        </div>
                        {CONNECTOR_TEMPLATES[newConnectorType]?.hint && (
                          <div className="bg-slate-50 border border-slate-200 rounded p-2.5 text-xs text-slate-700">
                            <strong>Setup Guide:</strong> {CONNECTOR_TEMPLATES[newConnectorType].hint}
                          </div>
                        )}
                        {newConnectorType === "DISCONNECTED" ? (
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 bg-amber-50/50 p-3 rounded border border-amber-200">
                            <div>
                              <Label>App Owner Email (Slack Lookup)</Label>
                              <Input
                                placeholder="owner@company.com"
                                value={newOwnerEmail}
                                onChange={(e) => setNewOwnerEmail(e.target.value)}
                              />
                            </div>
                            <div>
                              <Label>Slack Channel / User ID (Optional)</Label>
                              <Input
                                placeholder="#access-reviews or U01234567"
                                value={newOwnerSlackId}
                                onChange={(e) => setNewOwnerSlackId(e.target.value)}
                              />
                            </div>
                          </div>
                        ) : (
                          <>
                            <div>
                              <Label>Credentials JSON (Encrypted via Fernet at Rest)</Label>
                              <Textarea
                                rows={3}
                                className="font-mono text-xs"
                                value={newCredsJson}
                                onChange={(e) => setNewCredsJson(e.target.value)}
                              />
                            </div>
                            <div>
                              <Label>Config JSON</Label>
                              <Textarea
                                rows={3}
                                className="font-mono text-xs"
                                value={newConfigJson}
                                onChange={(e) => setNewConfigJson(e.target.value)}
                              />
                            </div>
                          </>
                        )}
                        <Button
                          onClick={handleSaveNewSystem}
                          disabled={!newName.trim() || createMutation.isPending}
                          className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
                        >
                          Save Built-In Integration
                        </Button>
                      </div>
                    )}
                  </DialogContent>
                </Dialog>

                <Dialog open={isAddOpen} onOpenChange={setIsAddOpen}>
                  <DialogTrigger asChild>
                    <Button className="bg-enterprise-teal hover:bg-enterprise-teal/90">
                      <Plus className="w-4 h-4 mr-2" />
                      Add System
                    </Button>
                  </DialogTrigger>
                  <DialogContent className="max-w-xl">
                    <DialogHeader>
                      <DialogTitle>Connect Enterprise System</DialogTitle>
                      <DialogDescription>
                        Connect a built-in cloud/SaaS vendor or set up a Slack-owned disconnected application.
                      </DialogDescription>
                    </DialogHeader>
                    <div className="space-y-4">
                      <div>
                        <Label htmlFor="add-system-name">System Name</Label>
                        <Input
                          id="add-system-name"
                          placeholder="e.g. Google Workspace Primary IdP"
                          value={newName}
                          onChange={(e) => setNewName(e.target.value)}
                        />
                      </div>
                      <div>
                        <Label>Connector Type</Label>
                        <Select value={newConnectorType} onValueChange={handleSelectConnectorType}>
                          <SelectTrigger>
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            {connectorTypes.map((item: any) => {
                              const val = Array.isArray(item) ? item[0] : item;
                              const label = Array.isArray(item) ? item[1] : item;
                              return (
                                <SelectItem key={val} value={val}>
                                  {label}
                                </SelectItem>
                              );
                            })}
                          </SelectContent>
                        </Select>
                      </div>
                      {CONNECTOR_TEMPLATES[newConnectorType]?.hint && (
                        <div className="bg-slate-50 border border-slate-200 rounded p-2.5 text-xs text-slate-700">
                          {CONNECTOR_TEMPLATES[newConnectorType].hint}
                        </div>
                      )}
                      {newConnectorType === "DISCONNECTED" ? (
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 bg-amber-50/50 p-3 rounded border border-amber-200">
                          <div>
                            <Label htmlFor="add-owner-email">App Owner Email (Slack Lookup)</Label>
                            <Input
                              id="add-owner-email"
                              placeholder="owner@company.com"
                              value={newOwnerEmail}
                              onChange={(e) => setNewOwnerEmail(e.target.value)}
                            />
                          </div>
                          <div>
                            <Label htmlFor="add-owner-slack">Or Slack Channel / User ID</Label>
                            <Input
                              id="add-owner-slack"
                              placeholder="#access-reviews or U01234567"
                              value={newOwnerSlackId}
                              onChange={(e) => setNewOwnerSlackId(e.target.value)}
                            />
                          </div>
                        </div>
                      ) : (
                        <>
                          <div>
                            <Label>Credentials JSON (Encrypted via Fernet at Rest)</Label>
                            <Textarea
                              rows={3}
                              className="font-mono text-xs"
                              value={newCredsJson}
                              onChange={(e) => setNewCredsJson(e.target.value)}
                            />
                          </div>
                          <div>
                            <Label>Config JSON (Domain, provisioning_strategy, Group Mappings)</Label>
                            <Textarea
                              rows={3}
                              className="font-mono text-xs"
                              value={newConfigJson}
                              onChange={(e) => setNewConfigJson(e.target.value)}
                            />
                          </div>
                        </>
                      )}
                      <label className="flex items-center gap-2 text-sm">
                        <input
                          type="checkbox"
                          checked={newIsTruth}
                          onChange={(e) => setNewIsTruth(e.target.checked)}
                        />
                        Designate as HRIS System of Truth
                      </label>
                      <Button
                        onClick={handleSaveNewSystem}
                        disabled={!newName.trim() || createMutation.isPending}
                        className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
                      >
                        Save Integration
                      </Button>
                    </div>
                  </DialogContent>
                </Dialog>
              </div>
            )}
          </div>

          <Dialog open={!!editingSystem} onOpenChange={(open) => !open && setEditingSystem(null)}>
            <DialogContent className="max-w-xl">
              <DialogHeader>
                <DialogTitle>Edit System Configuration & Slack Owner</DialogTitle>
                <DialogDescription>
                  Update Slack owner details, manifest configuration, or rotate encrypted credentials for {editingSystem?.name}.
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-4">
                <div>
                  <Label htmlFor="edit-system-name">System Name</Label>
                  <Input
                    id="edit-system-name"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                  />
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 bg-slate-50 p-3 rounded border border-slate-200">
                  <div>
                    <Label htmlFor="edit-owner-email">App Owner Email (Slack Lookup)</Label>
                    <Input
                      id="edit-owner-email"
                      placeholder="owner@company.com"
                      value={editOwnerEmail}
                      onChange={(e) => setEditOwnerEmail(e.target.value)}
                    />
                  </div>
                  <div>
                    <Label htmlFor="edit-owner-slack">Slack Channel / User ID</Label>
                    <Input
                      id="edit-owner-slack"
                      placeholder="#access-reviews or U01234567"
                      value={editOwnerSlackId}
                      onChange={(e) => setEditOwnerSlackId(e.target.value)}
                    />
                  </div>
                </div>
                {String(editingSystem?.connector_type || "").toUpperCase() !== "DISCONNECTED" && (
                  <>
                    <div>
                      <Label>Config / Manifest JSON</Label>
                      <Textarea
                        rows={5}
                        className="font-mono text-xs"
                        value={editConfigJson}
                        onChange={(e) => setEditConfigJson(e.target.value)}
                      />
                    </div>
                    <div>
                      <Label>Rotate Credentials JSON (Leave blank to retain existing Fernet secret)</Label>
                      <Textarea
                        rows={3}
                        className="font-mono text-xs"
                        placeholder='{"api_token": "new-secret"} (leave empty to keep current credentials)'
                        value={editCredsJson}
                        onChange={(e) => setEditCredsJson(e.target.value)}
                      />
                    </div>
                  </>
                )}
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={editIsTruth}
                    onChange={(e) => setEditIsTruth(e.target.checked)}
                  />
                  HRIS System of Truth
                </label>
                <Button
                  onClick={handleSaveEditSystem}
                  disabled={!editName.trim() || updateMutation.isPending}
                  className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
                >
                  Save Changes
                </Button>
              </div>
            </DialogContent>
          </Dialog>

          <Dialog
            open={!!manualRosterSystem}
            onOpenChange={(open) => !open && setManualRosterSystem(null)}
          >
            <DialogContent className="max-w-xl">
              <DialogHeader>
                <DialogTitle>
                  Upload User Roster ({manualRosterSystem?.name})
                </DialogTitle>
                <DialogDescription>
                  Upload a CSV export or paste `email, role` lines for this disconnected application when Slack is offline or you already have the roster.
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-4">
                <div>
                  <Label htmlFor="manual-roster-file">Upload CSV File (Optional)</Label>
                  <Input
                    id="manual-roster-file"
                    type="file"
                    accept=".csv,text/csv"
                    onChange={(e) => setManualRosterFile(e.target.files?.[0] || null)}
                  />
                </div>
                <div>
                  <Label htmlFor="manual-roster-text">Or Paste CSV / Email Roster</Label>
                  <Textarea
                    id="manual-roster-text"
                    rows={6}
                    className="font-mono text-xs"
                    value={manualRosterText}
                    onChange={(e) => setManualRosterText(e.target.value)}
                  />
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={manualAutoApprove}
                    onChange={(e) => setManualAutoApprove(e.target.checked)}
                  />
                  Import into system accounts immediately (uncheck to stage in Slack Evidence Verification Queue)
                </label>
                <Button
                  type="button"
                  onClick={handleManualRosterSubmit}
                  disabled={submitEvidenceMutation.isPending}
                  className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
                >
                  <Upload className="w-4 h-4 mr-2" />
                  {submitEvidenceMutation.isPending ? "Uploading..." : "Submit Disconnected Roster"}
                </Button>
              </div>
            </DialogContent>
          </Dialog>

          <IdentityWebhookDialog
            system={webhookSystem}
            onClose={() => setWebhookSystem(null)}
            isPending={simulateWebhookMutation.isPending}
            onSimulate={(systemId, payload, onResult) =>
              simulateWebhookMutation.mutate(
                { systemId, payload },
                { onSuccess: (resp) => onResult(resp.data) }
              )
            }
          />

          <SalesforceCloneDialog
            system={sfCloneSystem}
            onClose={() => setSfCloneSystem(null)}
            isPending={cloneSfMutation.isPending}
            onClone={(systemId, payload, onResult) =>
              cloneSfMutation.mutate(
                { systemId, ...payload },
                { onSuccess: (resp) => onResult(resp.data) }
              )
            }
          />

          <ZoomPhoneDialog
            system={zoomPhoneSystem}
            onClose={() => setZoomPhoneSystem(null)}
            isPending={assignZoomPhoneMutation.isPending}
            onAssign={(systemId, payload, onResult) =>
              assignZoomPhoneMutation.mutate(
                { systemId, ...payload },
                { onSuccess: (resp) => onResult(resp.data) }
              )
            }
          />

          <WorkspaceAliasSignatureDialog
            system={gwsSignatureSystem}
            onClose={() => setGwsSignatureSystem(null)}
          />

          <div className="grid lg:grid-cols-2 xl:grid-cols-3 gap-6">
            {systems.map((system) => {
              const isTruth = system.is_system_of_truth ?? system.isSystemOfTruth;
              const lastSync = system.last_sync ?? system.lastSyncAt;
              const connLabel = system.connector_type || system.type || "SAAS";
              const isDisconnected = String(connLabel).toUpperCase() === "DISCONNECTED";
              const supportsIdpWebhook =
                Boolean(isTruth) ||
                ["GOOGLE_WORKSPACE", "AZURE_AD", "HRIS_CSV", "SCIM"].includes(
                  String(connLabel).toUpperCase()
                );
              const supportsJiraWebhook = ["JIRA", "SERVICENOW"].includes(
                String(connLabel).toUpperCase()
              );
              const ownerDisplay =
                system.system_owner_email || system.system_owner_slack_id || null;

              return (
                <Card key={system.id} className="border-slate-200 hover:shadow-md transition-shadow">
                  <CardHeader className="pb-3">
                    <div className="flex justify-between items-start gap-2">
                      <div>
                        <CardTitle className="text-lg flex items-center gap-2 flex-wrap">
                          <span>{system.name}</span>
                          {isTruth && (
                            <span className="text-xs bg-blue-100 text-blue-800 px-2 py-0.5 rounded-full">
                              System of Truth
                            </span>
                          )}
                          {system.has_credentials && (
                            <span className="text-xs bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded-full inline-flex items-center gap-1">
                              <KeyRound className="w-3 h-3" /> Encrypted
                            </span>
                          )}
                        </CardTitle>
                        <CardDescription>{String(connLabel).replace(/_/g, " ")}</CardDescription>
                      </div>
                      <StatusBadge status={system.status || "ACTIVE"} />
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="text-xs text-slate-500">
                      Last Sync: {lastSync ? new Date(lastSync).toLocaleString() : "Never"}
                    </div>

                    {isDisconnected && (
                      <div className="bg-amber-50/70 border border-amber-200 rounded px-2.5 py-2 text-xs text-slate-800 flex items-center justify-between gap-2">
                        <div className="truncate">
                          <span className="font-semibold">Slack Owner:</span>{" "}
                          {ownerDisplay ? (
                            <span>
                              {system.system_owner_email || ""}
                              {system.system_owner_slack_id
                                ? ` (${system.system_owner_slack_id})`
                                : ""}
                            </span>
                          ) : (
                            <span className="text-amber-800">Not assigned yet</span>
                          )}
                        </div>
                        {canManageSystems && (
                          <button
                            type="button"
                            onClick={() => openEditDialog(system)}
                            className="text-enterprise-teal font-semibold hover:underline shrink-0"
                          >
                            Set Owner
                          </button>
                        )}
                      </div>
                    )}

                    {supportsIdpWebhook && (
                      <div className="bg-slate-50 border border-slate-200 rounded px-2.5 py-1.5 flex items-center justify-between gap-2 text-xs">
                        <code className="text-slate-700 truncate">
                          POST /api/webhooks/identity/{system.id}/
                        </code>
                        {canManageSystems && (
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 px-2 text-enterprise-teal hover:text-enterprise-teal/90"
                            aria-label={`IdP Webhook for ${system.name}`}
                            onClick={() => setWebhookSystem(system)}
                          >
                            <Radio className="w-3 h-3 mr-1" />
                            Simulate Event
                          </Button>
                        )}
                      </div>
                    )}
                    {supportsJiraWebhook && (
                      <div className="bg-amber-50 border border-amber-200 rounded px-2.5 py-1.5 flex items-center justify-between gap-2 text-xs">
                        <code className="text-amber-900 truncate">
                          POST /api/webhooks/jira/{system.id}/
                        </code>
                        <span className="text-amber-800 font-medium whitespace-nowrap">
                          ITSM Reconcile Hook
                        </span>
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2">
                      {!isDisconnected && canManageSystems && (
                        <>
                          <Button
                            variant="outline"
                            size="sm"
                            className="flex-1"
                            onClick={() => testMutation.mutate(String(system.id))}
                            disabled={testMutation.isPending}
                          >
                            <Play className="w-3 h-3 mr-1" />
                            Test
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            className="flex-1"
                            onClick={() => syncMutation.mutate(String(system.id))}
                            disabled={syncMutation.isPending}
                          >
                            <RefreshCw className="w-3 h-3 mr-1" />
                            Sync
                          </Button>
                        </>
                      )}
                      {String(connLabel).toUpperCase() === "GOOGLE_WORKSPACE" && canManageSystems && (
                        <Button
                          variant="outline"
                          size="sm"
                          aria-label={`Aliases and Signatures on ${system.name}`}
                          onClick={() => setGwsSignatureSystem(system)}
                        >
                          <MailPlus className="w-3 h-3 mr-1" />
                          Aliases & Sig
                        </Button>
                      )}
                      {String(connLabel).toUpperCase() === "SALESFORCE" && (
                        <Button
                          variant="outline"
                          size="sm"
                          aria-label={`Clone Profile on ${system.name}`}
                          onClick={() => setSfCloneSystem(system)}
                        >
                          <Copy className="w-3 h-3 mr-1" />
                          Clone Profile
                        </Button>
                      )}
                      {String(connLabel).toUpperCase() === "ZOOM" && (
                        <Button
                          variant="outline"
                          size="sm"
                          aria-label={`Assign Zoom Phone on ${system.name}`}
                          onClick={() => setZoomPhoneSystem(system)}
                        >
                          <PhoneCall className="w-3 h-3 mr-1" />
                          Assign Phone
                        </Button>
                      )}
                      {isDisconnected && (
                        <>
                          <Button
                            variant="outline"
                            size="sm"
                            className="flex-1"
                            onClick={async () => {
                              try {
                                const resp = await systemService.requestSlackSync(system.id);
                                toast({
                                  title: "Slack Request Dispatched",
                                  description:
                                    resp.data?.message ||
                                    `Requested fresh roster from owner of ${system.name}.`,
                                });
                              } catch (err: any) {
                                toast({
                                  title: "Slack Request Failed",
                                  description:
                                    err?.message || "Set an App Owner Email or Slack ID first.",
                                  variant: "destructive",
                                });
                              }
                            }}
                          >
                            Request Slack List
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            aria-label={`Upload Roster for ${system.name}`}
                            onClick={() => setManualRosterSystem(system)}
                          >
                            <Upload className="w-3 h-3 mr-1" />
                            Upload Roster
                          </Button>
                        </>
                      )}
                      {canManageSystems && (
                        <>
                          <Button
                            variant="outline"
                            size="sm"
                            aria-label={`Edit ${system.name}`}
                            onClick={() => openEditDialog(system)}
                          >
                            <Edit3 className="w-3 h-3" />
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            aria-label={`Delete ${system.name}`}
                            className="text-red-600 hover:text-red-700"
                            onClick={() => {
                              if (window.confirm(`Delete system '${system.name}'?`)) {
                                deleteMutation.mutate(String(system.id));
                              }
                            }}
                            disabled={deleteMutation.isPending}
                          >
                            <Trash2 className="w-3 h-3" />
                          </Button>
                        </>
                      )}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
            {systems.length === 0 && (
              <div className="col-span-full border border-dashed border-slate-300 rounded-lg p-10 text-center text-slate-500">
                No systems connected yet. Click <strong>Connector Studio</strong> or{" "}
                <strong>Add System</strong> to onboard your first integration.
              </div>
            )}
          </div>

          <SlackVerificationQueueCard />

          {discoveredSystems.length > 0 && (
            <Card className="border-indigo-200 bg-indigo-50/30">
              <CardHeader className="pb-3">
                <CardTitle className="text-lg flex items-center gap-2">
                  <Sparkles className="w-5 h-5 text-indigo-600" />
                  <span>Shadow SaaS Discovery ({discoveredSystems.length} Unmanaged Apps)</span>
                </CardTitle>
                <CardDescription>
                  Detected via IdP OAuth grants. Convert any unmanaged app into a Slack-reviewed Disconnected App in one click.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {discoveredSystems.map((disc) => (
                  <div
                    key={String(disc.id)}
                    className="bg-white border border-slate-200 rounded-lg p-3 flex flex-wrap items-center justify-between gap-3 text-sm"
                  >
                    <div>
                      <div className="font-semibold text-slate-900">{disc.name}</div>
                      <div className="text-xs text-slate-500">
                        Domain: {disc.domain || "unknown"} | OAuth Users: {disc.user_count ?? 1}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {canManageSystems && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setDiscName(disc.name);
                            setStudioMode("disconnected");
                            setIsStudioOpen(true);
                          }}
                        >
                          Onboard with Slack Owner
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => ignoreDiscoveredMut.mutate(disc.id)}
                      >
                        <EyeOff className="w-3.5 h-3.5 mr-1" />
                        Ignore
                      </Button>
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          <Card id="jml-queue" className="border-slate-200">
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <ShieldAlert className="w-5 h-5 text-enterprise-teal" />
                    <span>Automated JML Lifecycle Queue (Shadow Dry-Run & Approval Gate)</span>
                  </CardTitle>
                  <CardDescription>
                    Review Joiner birthright grants, Leaver cross-system revocations, and Atlassian Jira remediation tickets.
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <div className="flex rounded-md border border-slate-200 bg-slate-50 p-0.5 text-xs">
                    <button
                      type="button"
                      onClick={() => setJmlFilter("ALL")}
                      className={`px-2.5 py-1 rounded ${
                        jmlFilter === "ALL" ? "bg-white font-semibold shadow-sm" : "text-slate-600"
                      }`}
                    >
                      All ({lifecycleActions.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setJmlFilter("ACTIONABLE")}
                      className={`px-2.5 py-1 rounded ${
                        jmlFilter === "ACTIONABLE"
                          ? "bg-white font-semibold shadow-sm"
                          : "text-slate-600"
                      }`}
                    >
                      Actionable
                    </button>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => reconcileTicketsMutation.mutate()}
                    disabled={reconcileTicketsMutation.isPending}
                  >
                    <RefreshCw className="w-3.5 h-3.5 mr-1.5" />
                    {reconcileTicketsMutation.isPending
                      ? "Reconciling Tickets..."
                      : "Reconcile Jira Tickets"}
                  </Button>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              {visibleLifecycleActions.length === 0 ? (
                <div className="text-sm text-slate-500 py-6 text-center">
                  No matching JML lifecycle actions. Import an HRIS CSV to evaluate Joiner, Mover, and Leaver policies.
                </div>
              ) : (
                <div className="space-y-3">
                  {visibleLifecycleActions.map((act) => {
                    const triggerLabel = act.trigger || act.event_type || "JML";
                    const sysLabel = act.system_name || act.target_system_name || "";
                    const reasonLabel = act.reason || act.rationale || "";
                    const canApprove = [
                      "PENDING_APPROVAL",
                      "DRY_RUN_PLANNED",
                      "PLANNED_DRY_RUN",
                      "LOCKED_BY_GUARDRAIL",
                    ].includes(act.status);

                    return (
                      <div
                        key={String(act.id)}
                        className="flex flex-wrap items-center justify-between gap-4 border border-slate-200 bg-white rounded-lg p-3 text-sm"
                      >
                        <div className="space-y-1">
                          <div className="font-medium text-slate-900">
                            [{triggerLabel}] {act.action_type} <code>{act.access_level}</code>{" "}
                            {sysLabel ? `on ${sysLabel} ` : ""}for{" "}
                            <span className="font-semibold">{act.user_email}</span>
                          </div>
                          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                            <StatusBadge status={act.status} />
                            {act.ticket_id && (
                              <span className="font-mono text-indigo-700">
                                Ticket: {act.ticket_id}
                              </span>
                            )}
                            {reasonLabel && <span>{reasonLabel}</span>}
                          </div>
                        </div>
                        <div className="flex gap-2">
                          {canApprove && (
                            <>
                              <Button
                                size="sm"
                                className="bg-enterprise-teal hover:bg-enterprise-teal/90"
                                onClick={() => approveLifecycleMutation.mutate(act.id)}
                                disabled={approveLifecycleMutation.isPending}
                              >
                                <CheckCircle2 className="w-3 h-3 mr-1" />
                                Approve
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => rejectLifecycleMutation.mutate(act.id)}
                                disabled={rejectLifecycleMutation.isPending}
                              >
                                <XCircle className="w-3 h-3 mr-1" />
                                Reject
                              </Button>
                            </>
                          )}
                          {act.status === "APPROVED" && (
                            <Button
                              size="sm"
                              className="bg-emerald-700 hover:bg-emerald-800 text-white"
                              onClick={() => executeLifecycleMutation.mutate(act.id)}
                              disabled={executeLifecycleMutation.isPending}
                            >
                              <Play className="w-3 h-3 mr-1" />
                              Execute Now
                            </Button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </Layout>
  );
};

export default SystemConnectors;
