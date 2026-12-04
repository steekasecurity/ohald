import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { systemService } from '@/services/systemService';
import { CreateSystemRequest, UpdateSystemRequest } from '@/types/api';
import { useToast } from '@/hooks/use-toast';

export const useSystemsApi = () => {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const useGetSystems = (params?: { page?: number; limit?: number; type?: string }) =>
    useQuery({
      queryKey: ['systems', params],
      queryFn: () => systemService.getSystems(params),
    });

  const useGetSystem = (id: string) =>
    useQuery({
      queryKey: ['systems', id],
      queryFn: () => systemService.getSystem(id),
      enabled: !!id,
    });

  const useCreateSystem = () =>
    useMutation({
      mutationFn: (data: CreateSystemRequest | Record<string, any>) =>
        systemService.createSystem(data),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        toast({ title: 'System Created', description: 'System integration saved.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Error', description: error.message, variant: 'destructive' });
      },
    });

  const useUpdateSystem = () =>
    useMutation({
      mutationFn: ({ id, data }: { id: string; data: UpdateSystemRequest | Record<string, any> }) =>
        systemService.updateSystem(id, data),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        toast({ title: 'System Updated', description: 'Configuration saved.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Error', description: error.message, variant: 'destructive' });
      },
    });

  const useDeleteSystem = () =>
    useMutation({
      mutationFn: (id: string) => systemService.deleteSystem(id),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        toast({ title: 'System Deleted', description: 'System removed.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Error', description: error.message, variant: 'destructive' });
      },
    });

  const useSyncSystem = () =>
    useMutation({
      mutationFn: (id: string) => systemService.syncSystem(id),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        toast({ title: 'Sync Triggered', description: 'System synchronization started.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Sync Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useTestConnection = () =>
    useMutation({
      mutationFn: (id: string) => systemService.testConnection(id),
      onSuccess: (response) => {
        toast({
          title: 'Connection Successful',
          description: response.data?.status || 'Verified connectivity.',
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Connection Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useGenerateConnector = () =>
    useMutation({
      mutationFn: (data: Record<string, any>) => systemService.generateConnector(data),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        toast({
          title: 'Connector Generated',
          description: 'Declarative REST manifest & Python scaffold ready.',
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Generation Error', description: error.message, variant: 'destructive' });
      },
    });

  const usePreviewConnector = () =>
    useMutation({
      mutationFn: (data: { manifest: Record<string, any>; credentials?: Record<string, any> }) =>
        systemService.previewConnector(data),
      onError: (error: Error) => {
        toast({ title: 'Preview Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useImportHrisCsv = () =>
    useMutation({
      mutationFn: ({ systemId, ...payload }: { systemId: string; csv_text?: string; file?: File; preset?: string }) =>
        systemService.importHrisCsv(systemId, payload),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        queryClient.invalidateQueries({ queryKey: ['lifecycle-actions'] });
        toast({
          title: 'HRIS CSV Imported',
          description: 'Identities reconciled and JML lifecycle policies evaluated.',
        });
      },
      onError: (error: Error) => {
        toast({ title: 'CSV Import Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useGetLifecycleActions = () =>
    useQuery({
      queryKey: ['lifecycle-actions'],
      queryFn: () => systemService.getLifecycleActions(),
    });

  const useApproveLifecycleAction = () =>
    useMutation({
      mutationFn: (id: string | number) => systemService.approveLifecycleAction(id),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['lifecycle-actions'] });
        toast({ title: 'JML Action Approved', description: 'Action approved and ready for execution.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Approval Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useExecuteLifecycleAction = () =>
    useMutation({
      mutationFn: (id: string | number) => systemService.executeLifecycleAction(id),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['lifecycle-actions'] });
        toast({ title: 'JML Action Executed', description: 'Downstream provisioning/revocation processed.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Execution Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useRejectLifecycleAction = () =>
    useMutation({
      mutationFn: (id: string | number) => systemService.rejectLifecycleAction(id),
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['lifecycle-actions'] });
        toast({ title: 'JML Action Rejected', description: 'Action marked rejected.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Rejection Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useSubmitManualEvidence = () =>
    useMutation({
      mutationFn: ({
        systemId,
        ...payload
      }: {
        systemId: string | number;
        csv_text?: string;
        users_text?: string;
        file?: File;
        auto_approve?: boolean;
        evidence_url?: string;
      }) => systemService.submitManualEvidence(systemId, payload),
      onSuccess: (resp) => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        queryClient.invalidateQueries({ queryKey: ['verifications'] });
        toast({
          title:
            resp.data?.status === 'approved'
              ? 'Disconnected Roster Synced'
              : 'Evidence Staged for Review',
          description: `Processed ${resp.data?.extracted_count ?? 0} user accounts.`,
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Evidence Upload Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useSimulateIdentityWebhook = () =>
    useMutation({
      mutationFn: ({ systemId, payload }: { systemId: string | number; payload: Record<string, any> }) =>
        systemService.simulateIdentityWebhook(systemId, payload),
      onSuccess: (resp) => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        queryClient.invalidateQueries({ queryKey: ['lifecycle-actions'] });
        queryClient.invalidateQueries({ queryKey: ['campaigns'] });
        toast({
          title: 'Identity Webhook Processed',
          description: `${resp.data?.transition || 'Event'} processed (${resp.data?.actions_created ?? 0} JML actions created).`,
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Webhook Simulation Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useReconcileLifecycleTickets = () =>
    useMutation({
      mutationFn: () => systemService.reconcileLifecycleTickets(),
      onSuccess: (resp) => {
        queryClient.invalidateQueries({ queryKey: ['lifecycle-actions'] });
        queryClient.invalidateQueries({ queryKey: ['campaigns'] });
        queryClient.invalidateQueries({ queryKey: ['recommendations'] });
        toast({
          title: 'ITSM Tickets Reconciled',
          description: `Checked ${resp.data?.tickets_checked ?? 0} tickets — Verified: ${
            (resp.data?.lifecycle_reconciled ?? 0) + (resp.data?.recommendations_verified ?? 0)
          }, Drift Alerts: ${resp.data?.verification_failures ?? 0}.`,
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Ticket Reconciliation Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useCloneSalesforceUser = () =>
    useMutation({
      mutationFn: ({
        systemId,
        ...payload
      }: {
        systemId: string | number;
        source_user: string;
        target_email: string;
        target_first_name?: string;
        target_last_name?: string;
        dry_run?: boolean;
      }) => systemService.cloneSalesforceUser(systemId, payload),
      onSuccess: (resp, vars) => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        toast({
          title: vars.dry_run ? 'Salesforce Clone Preview Ready' : 'Salesforce Profile Cloned',
          description: vars.dry_run
            ? `Discovered entitlements for ${vars.target_email}.`
            : `Target Salesforce user ID: ${resp.data?.target_user_id || 'updated'}.`,
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Salesforce Clone Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useAssignZoomPhone = () =>
    useMutation({
      mutationFn: ({
        systemId,
        ...payload
      }: {
        systemId: string | number;
        user_email: string;
        preferred_area_code?: string;
        site_id?: string;
        phone_number?: string;
        dry_run?: boolean;
      }) => systemService.assignZoomPhone(systemId, payload),
      onSuccess: (resp, vars) => {
        queryClient.invalidateQueries({ queryKey: ['systems'] });
        toast({
          title: vars.dry_run ? 'Zoom Phone Dry-Run Ready' : 'Zoom Phone Assigned',
          description:
            resp.data?.assigned_phone_number ||
            resp.data?.candidate_phone_number ||
            'Processed Zoom Phone pool request.',
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Zoom Phone Assignment Failed', description: error.message, variant: 'destructive' });
      },
    });

  return {
    useGetSystems,
    useGetSystem,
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
  };
};
