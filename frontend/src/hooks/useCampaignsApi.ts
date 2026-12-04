import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { campaignService } from '@/services/campaignService';
import { useToast } from '@/hooks/use-toast';

export const useCampaignsApi = () => {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const invalidateReviewState = () => {
    queryClient.invalidateQueries({ queryKey: ['campaigns'] });
    queryClient.invalidateQueries({ queryKey: ['recommendations'] });
    queryClient.invalidateQueries({ queryKey: ['deprovisioning'] });
    queryClient.invalidateQueries({ queryKey: ['campaign-schedules'] });
  };

  const useGetCampaigns = (params?: { page?: number; limit?: number; status?: string }) =>
    useQuery({
      queryKey: ['campaigns', params],
      queryFn: () => campaignService.getCampaigns(params),
    });

  const useStartReviewNow = () =>
    useMutation({
      mutationFn: (data: {
        name: string;
        system_ids: Array<number | string>;
        review_scope?: 'ALL_ACCESS' | 'PRIVILEGED_ONLY';
      }) => campaignService.startReviewNow(data),
      onSuccess: () => {
        invalidateReviewState();
        toast({
          title: 'Near-Real-Time Review Executed',
          description: 'Target systems synced and access findings generated.',
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Review Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useCompleteCampaign = () =>
    useMutation({
      mutationFn: (id: string | number) => campaignService.completeCampaign(id),
      onSuccess: () => {
        invalidateReviewState();
        toast({
          title: 'Campaign Completed',
          description: 'Pending revocations queued, ITSM tickets created, and webhooks dispatched.',
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Completion Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useDeleteCampaign = () =>
    useMutation({
      mutationFn: (id: string | number) => campaignService.deleteCampaign(id),
      onSuccess: () => {
        invalidateReviewState();
        toast({ title: 'Campaign Deleted', description: 'The campaign has been removed.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Error', description: error.message, variant: 'destructive' });
      },
    });

  const useGetRecommendations = (campaignId?: string | number | null) =>
    useQuery({
      queryKey: ['recommendations', campaignId],
      queryFn: () => campaignService.getRecommendations({ campaign: campaignId! }),
      enabled: Boolean(campaignId),
    });

  const useApproveRecommendation = () =>
    useMutation({
      mutationFn: ({ id, expiresAt }: { id: string | number; expiresAt?: string }) =>
        campaignService.approveRecommendation(id, expiresAt),
      onSuccess: () => {
        invalidateReviewState();
        toast({ title: 'Finding Approved', description: 'Access certified and logged.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Approval Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useRejectRecommendation = () =>
    useMutation({
      mutationFn: (id: string | number) => campaignService.rejectRecommendation(id),
      onSuccess: () => {
        invalidateReviewState();
        toast({ title: 'Finding Rejected', description: 'Recommendation marked rejected.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Error', description: error.message, variant: 'destructive' });
      },
    });

  const useRevokeRecommendation = () =>
    useMutation({
      mutationFn: (id: string | number) => campaignService.revokeRecommendation(id),
      onSuccess: () => {
        invalidateReviewState();
        toast({
          title: 'Staged for Strong-Gate Revocation',
          description: 'Queued in the Deprovisioning Strong-Gate for execution.',
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Revoke Queue Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useDowngradeRecommendation = () =>
    useMutation({
      mutationFn: ({ id, targetRole }: { id: string | number; targetRole?: string }) =>
        campaignService.downgradeRecommendation(id, targetRole || 'member'),
      onSuccess: () => {
        invalidateReviewState();
        toast({
          title: 'Access Downgraded',
          description: 'Privilege reduced to least-privilege role and audit logged.',
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Downgrade Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useBatchApproveVerified = () =>
    useMutation({
      mutationFn: (campaignId: string | number) => campaignService.batchApproveVerified(campaignId),
      onSuccess: (resp) => {
        invalidateReviewState();
        toast({
          title: 'Verified Access Certified',
          description: `Approved ${resp.data?.approved_count ?? 0} baseline findings (${resp.data?.remaining_exceptions ?? 0} exceptions remaining).`,
        });
      },
      onError: (error: Error) => {
        toast({ title: 'Batch Approve Failed', description: error.message, variant: 'destructive' });
      },
    });

  const useGetDeprovisioningQueue = () =>
    useQuery({
      queryKey: ['deprovisioning'],
      queryFn: () => campaignService.getDeprovisioningQueue(),
    });

  const useApproveDeprovisioning = () =>
    useMutation({
      mutationFn: (id: string | number) => campaignService.approveDeprovisioning(id),
      onSuccess: () => {
        invalidateReviewState();
        toast({ title: 'Revocation Approved', description: 'Ready for technical execution.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Gate Approval Denied', description: error.message, variant: 'destructive' });
      },
    });

  const useExecuteDeprovisioning = () =>
    useMutation({
      mutationFn: (id: string | number) => campaignService.executeDeprovisioning(id),
      onSuccess: () => {
        invalidateReviewState();
        toast({
          title: 'Revocation Executed',
          description: 'Downstream connector removed access and recorded evidence.',
        });
      },
      onError: (error: Error) => {
        invalidateReviewState();
        toast({
          title: 'Execution Escalated / Failed',
          description: error.message,
          variant: 'destructive',
        });
      },
    });

  const useRejectDeprovisioning = () =>
    useMutation({
      mutationFn: (id: string | number) => campaignService.rejectDeprovisioning(id),
      onSuccess: () => {
        invalidateReviewState();
        toast({ title: 'Deprovisioning Rejected', description: 'Removed from active gate queue.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Error', description: error.message, variant: 'destructive' });
      },
    });

  const useGetSchedules = () =>
    useQuery({
      queryKey: ['campaign-schedules'],
      queryFn: () => campaignService.getSchedules(),
    });

  const useCreateSchedule = () =>
    useMutation({
      mutationFn: (data: {
        name: string;
        frequency: 'DAILY' | 'WEEKLY' | 'MONTHLY' | 'QUARTERLY' | 'SEMI_ANNUAL' | string;
        review_scope?: 'ALL_ACCESS' | 'PRIVILEGED_ONLY';
        target_systems: Array<number | string>;
        next_run: string;
        is_active?: boolean;
      }) => campaignService.createSchedule(data),
      onSuccess: () => {
        invalidateReviewState();
        toast({ title: 'Recurring Schedule Saved', description: 'Automated schedule is active.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Schedule Error', description: error.message, variant: 'destructive' });
      },
    });

  const useUpdateSchedule = () =>
    useMutation({
      mutationFn: ({
        id,
        data,
      }: {
        id: string | number;
        data: Record<string, any>;
      }) => campaignService.updateSchedule(id, data),
      onSuccess: () => {
        invalidateReviewState();
        toast({ title: 'Schedule Updated', description: 'Schedule configuration saved.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Schedule Update Error', description: error.message, variant: 'destructive' });
      },
    });

  const useDeleteSchedule = () =>
    useMutation({
      mutationFn: (id: string | number) => campaignService.deleteSchedule(id),
      onSuccess: () => {
        invalidateReviewState();
        toast({ title: 'Schedule Deleted', description: 'Recurring schedule removed.' });
      },
      onError: (error: Error) => {
        toast({ title: 'Error', description: error.message, variant: 'destructive' });
      },
    });

  return {
    useGetCampaigns,
    useStartReviewNow,
    useCompleteCampaign,
    useDeleteCampaign,
    useGetRecommendations,
    useApproveRecommendation,
    useRejectRecommendation,
    useRevokeRecommendation,
    useDowngradeRecommendation,
    useBatchApproveVerified,
    useGetDeprovisioningQueue,
    useApproveDeprovisioning,
    useExecuteDeprovisioning,
    useRejectDeprovisioning,
    useGetSchedules,
    useCreateSchedule,
    useUpdateSchedule,
    useDeleteSchedule,
  };
};
