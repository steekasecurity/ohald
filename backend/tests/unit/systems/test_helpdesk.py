import pytest
from apps.systems.services.helpdesk import HelpdeskService

def test_helpdesk_service_create_ticket():
    """
    Unit test to explicitly verify HelpdeskService ticket creation (Phase 5.2).
    """
    service = HelpdeskService()
    ticket_id = service.create_ticket(
        user_email="alice@company.com",
        system_name="AWS",
        role="Admin",
        justification="Needs urgent patch access"
    )
    
    assert ticket_id is not None
    assert ticket_id.startswith("JIRA-")
    
    # Check ticket number is a valid 4-digit integer
    num_part = ticket_id.split("-")[1]
    assert len(num_part) == 4
    assert num_part.isdigit()

def test_helpdesk_service_check_status():
    """
    Unit test to explicitly verify HelpdeskService ticket status tracking.
    """
    service = HelpdeskService()
    ticket_id = "JIRA-1234"
    status_str = service.check_ticket_status(ticket_id)
    
    assert status_str == "APPROVED"
