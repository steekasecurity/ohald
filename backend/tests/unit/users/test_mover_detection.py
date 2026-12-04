import pytest
from apps.users.models import User
from apps.systems.models import System, SystemUser
from apps.reviews.models import Campaign, Recommendation
from apps.systems.services.identity_registry import IdentityRegistryService

@pytest.mark.django_db
class TestDeltaReviewTrigger:
    """
    Tests for Phase 3.1: The "Mover" Problem (Delta Reviews).
    """

    def test_hris_change_triggers_delta_campaign(self, system_factory, user_factory):
        # 1. Setup HRIS system
        hris = system_factory.create(name="Workday", is_system_of_truth=True)
        
        # Setup manager
        user_factory.create(email="admin@test.com", name="Admin User")
        
        # Setup target system
        aws = system_factory.create(name="AWS Production", is_system_of_truth=False)
        
        # 2. Existing user in DB with old dept
        user = user_factory.create(
            email="mover@test.com", 
            name="Mover User", 
            department="Engineering", 
            title="Software Engineer",
            role='ANALYST'
        )
        
        # 3. Existing SystemUser records
        SystemUser.objects.create(
            system=hris,
            user_id="mover-123",
            name="Mover User",
            email="mover@test.com",
            status="active"
        )
        SystemUser.objects.create(
            system=aws,
            user_id="mover-aws",
            name="Mover User",
            email="mover@test.com",
            status="active"
        )

        # 4. Sync new data via Registry (simulating a Mover)
        registry = IdentityRegistryService()
        registry.register_user(
            system=hris,
            account=None,
            user_id="mover-123",
            name="Mover User",
            email="mover@test.com",
            status="active",
            raw_data={
                "department": "Product", 
                "title": "Product Manager",
                "manager_email": "admin@test.com"
            }
        )

        # 5. Verify User model was updated
        user.refresh_from_db()
        assert user.department == "Product"
        assert user.title == "Product Manager"

        # 6. Verify Delta Campaign was created
        delta_campaign = Campaign.all_objects.filter(name__icontains="Mover User").first()
        assert delta_campaign is not None
        assert delta_campaign.status == Campaign.CampaignStatus.ACTIVE

        # 7. Verify Recommendation was created and assigned to manager
        recommendation = Recommendation.all_objects.filter(campaign=delta_campaign).first()
        assert recommendation is not None
        assert recommendation.reviewer.email == "admin@test.com"
        assert "REVOKE" in recommendation.ai_action
