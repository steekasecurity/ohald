import pytest
from unittest.mock import patch
from apps.reviews.models import Campaign, Recommendation
from apps.reviews.services.verification_service import VerificationService
from apps.reviews.services.report_service import ReportService
from apps.systems.models import SystemUser

@pytest.mark.django_db
class TestVerificationService:
    def test_verify_campaign_remediation_success(self, campaign_factory, recommendation_factory, system_factory, system_user_factory):
        import uuid
        from apps.core.context import set_current_organization_id, clear_current_organization_id
        
        org_id = uuid.uuid4()
        set_current_organization_id(org_id)
        
        try:
            # Setup
            campaign = campaign_factory.create(status=Campaign.CampaignStatus.COMPLETED, organization_id=org_id)
            system = system_factory.create(organization_id=org_id)
            campaign.target_systems.add(system)
            
            # Recommendation to revoke
            rec = recommendation_factory.create(
                campaign=campaign,
                ai_action=Recommendation.AIAction.REVOKE,
                status=Recommendation.RecommendationStatus.APPROVED_MANUAL,
                remediation_verified=False,
                organization_id=org_id
            )
            
            # Mock SyncService.sync_system
            with patch('apps.reviews.services.verification_service.SyncService') as MockSyncService:
                mock_sync = MockSyncService.return_value
                
                # Case 1: User still exists and is active -> verification fails
                system_user_factory.create(system=system, email=rec.user.email, status='ACTIVE', organization_id=org_id)
                
                service = VerificationService()
                service.verify_campaign_remediation(campaign.id)
                
                rec.refresh_from_db()
                assert rec.remediation_verified is False
                assert mock_sync.sync_system.called
                
                # Case 2: User is gone -> verification succeeds
                SystemUser.objects.filter(system=system, email=rec.user.email).delete()
                
                service.verify_campaign_remediation(campaign.id)
                
                rec.refresh_from_db()
                assert rec.remediation_verified is True
                assert rec.remediated_at is not None
        finally:
            clear_current_organization_id()

    def test_verify_campaign_remediation_inactive(self, campaign_factory, recommendation_factory, system_factory, system_user_factory):
        import uuid
        from apps.core.context import set_current_organization_id, clear_current_organization_id
        
        org_id = uuid.uuid4()
        set_current_organization_id(org_id)
        
        try:
            # Setup
            campaign = campaign_factory.create(status=Campaign.CampaignStatus.COMPLETED, organization_id=org_id)
            system = system_factory.create(organization_id=org_id)
            campaign.target_systems.add(system)
            
            rec = recommendation_factory.create(
                campaign=campaign,
                ai_action=Recommendation.AIAction.REVOKE,
                status=Recommendation.RecommendationStatus.APPROVED_AI,
                remediation_verified=False,
                organization_id=org_id
            )
            
            # Mock SyncService
            with patch('apps.reviews.services.verification_service.SyncService') as MockSyncService:
                # User exists but is INACTIVE
                system_user_factory.create(system=system, email=rec.user.email, status='INACTIVE', organization_id=org_id)
                
                service = VerificationService()
                service.verify_campaign_remediation(campaign.id)
                
                rec.refresh_from_db()
                assert rec.remediation_verified is True
                assert rec.remediated_at is not None
        finally:
            clear_current_organization_id()

@pytest.mark.django_db
class TestReportService:
    def test_generate_audit_report(self, campaign_factory, recommendation_factory):
        import uuid
        from apps.core.context import set_current_organization_id, clear_current_organization_id
        
        org_id = uuid.uuid4()
        set_current_organization_id(org_id)
        
        try:
            campaign = campaign_factory.create(organization_id=org_id)
            recommendation_factory.create(campaign=campaign, ai_action='REVOKE', status='APPROVED_AI', organization_id=org_id)
            
            service = ReportService()
            csv_content = service.generate_csv_report(campaign.id)
            
            assert 'Subject Name' in csv_content
            assert 'DEPROVISION MANDATED' in csv_content
            assert 'RATIONALE' in csv_content
        finally:
            clear_current_organization_id()

