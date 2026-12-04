import pytest
from django.utils import timezone
from datetime import timedelta
from apps.reviews.models import CampaignSchedule, Campaign
from apps.reviews.tasks import process_schedules
from apps.reviews.services.review_service import ReviewService
from unittest.mock import patch, MagicMock

@pytest.mark.django_db
def test_process_schedules_triggers_due_campaigns(system_factory):
    # Setup
    # We need an HRIS system for ReviewService.start_review to work (even if mocked, it might be checked)
    hris = system_factory.create(is_system_of_truth=True, status='ACTIVE')
    system = system_factory.create(is_system_of_truth=False)
    
    now = timezone.now()
    schedule = CampaignSchedule.objects.create(
        name="Weekly Review",
        frequency=CampaignSchedule.Frequency.WEEKLY,
        next_run=now - timedelta(minutes=1),
        is_active=True
    )
    schedule.target_systems.add(system)
    
    with patch.object(ReviewService, 'start_review') as mock_start:
        mock_start.return_value = MagicMock(spec=Campaign)
        
        process_schedules()
        
        # Assert
        mock_start.assert_called_once()
        args, kwargs = mock_start.call_args
        assert kwargs['name'] == "Weekly Review"
        assert list(kwargs['system_ids']) == [system.id]
        assert kwargs['requester'] is None # Requester
        
        # Verify schedule updated
        schedule.refresh_from_db()
        assert schedule.last_run is not None
        assert schedule.next_run > now
        # For weekly, it should be roughly 7 days later
        assert schedule.next_run >= now + timedelta(days=6)

@pytest.mark.django_db
def test_process_schedules_skips_inactive_or_future_schedules(system_factory):
    now = timezone.now()
    
    # Inactive schedule
    inactive = CampaignSchedule.objects.create(
        name="Inactive",
        frequency=CampaignSchedule.Frequency.WEEKLY,
        next_run=now - timedelta(minutes=1),
        is_active=False
    )
    
    # Future schedule
    future = CampaignSchedule.objects.create(
        name="Future",
        frequency=CampaignSchedule.Frequency.WEEKLY,
        next_run=now + timedelta(days=1),
        is_active=True
    )
    
    with patch.object(ReviewService, 'start_review') as mock_start:
        process_schedules()
        mock_start.assert_not_called()
