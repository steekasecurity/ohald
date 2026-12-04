import os
import sys
import django
from pathlib import Path

# Setup Django
backend_path = Path(__file__).parent.parent / "backend"
sys.path.append(str(backend_path))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from apps.reviews.models import Campaign, Recommendation

def show_results():
    try:
        # Get the most recent campaign (from bootstrap)
        campaign = Campaign.objects.latest('id')
        recs = Recommendation.objects.filter(campaign=campaign)
        
        print(f"\n===============================================================")
        print(f"ACCESS REVIEW SUMMARY: {campaign.name.upper()}")
        print(f"===============================================================")
        print(f"STATUS:            {campaign.status}")
        print(f"IDENTITIES SCAN:   {recs.count()}")
        print(f"---------------------------------------------------------------\n")

        for rec in recs:
            risk_level = "CRITICAL" if rec.ai_action == "REVOKE" else "INFORMATIONAL"
            print(f"ACTION: {rec.ai_action:<8} | RISK: {risk_level}")
            identity_name = rec.user.name if rec.user else (rec.user_id_external or "Orphaned External Account")
            identity_email = rec.user.email if rec.user else (rec.user_id_external or "unmapped")
            print(f"   Identity:  {identity_name} ({identity_email})")
            print(f"   Context:   {rec.access_level}")
            print(f"   Technical: {rec.ai_citation}")
            
            if rec.matching_evidence:
                evidence = rec.matching_evidence.get('reason') or "Identity Drift Detected"
                print(f"   Evidence:  {evidence}")
            
            reviewer = rec.reviewer.name if rec.reviewer else "UNASSIGNED"
            print(f"   Sign-off:  {reviewer}")
            print(f"   -----------------------------------------------------------")

        print(f"\n===============================================================")
        print(f"END OF SUMMARY")
        print(f"===============================================================\n")

    except Exception as e:
        print(f"ERROR: Failed to retrieve results: {e}")

if __name__ == "__main__":
    show_results()
