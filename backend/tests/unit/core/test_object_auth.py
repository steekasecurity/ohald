import pytest
import uuid
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from guardian.shortcuts import assign_perm

@pytest.mark.django_db
class TestObjectLevelAuthorization:
    """
    Validation tests for Phase 17.4: Granular Object-Level Access Control.
    """

    def test_analyst_can_only_see_authorized_campaigns(self, user_factory, campaign_factory):
        # 1. Setup
        analyst = user_factory.create(role='ANALYST', organization_id=uuid.uuid4())
        api_client = APIClient()
        api_client.force_authenticate(user=analyst)
        
        # Manually set context for factory creation to ensure they have an org_id
        from apps.core.context import set_current_organization_id, clear_current_organization_id
        set_current_organization_id(analyst.organization_id)
        
        try:
            authorized_campaign = campaign_factory.create(name="Auth-OK")
            unauthorized_campaign = campaign_factory.create(name="Auth-NO")
            
            # Assign explicit permission only to one
            assign_perm('reviews.view_campaign', analyst, authorized_campaign)
            
            # 2. Act: Fetch list
            url = reverse('campaign-list')
            response = api_client.get(url)
            
            # 3. Assertions
            assert response.status_code == status.HTTP_200_OK
            results = response.json()
            
            campaign_names = [c['name'] for c in results]
            assert "Auth-OK" in campaign_names
            assert "Auth-NO" not in campaign_names
        finally:
            clear_current_organization_id()
