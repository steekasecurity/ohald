import os
import sys
import django
import csv
import argparse
from pathlib import Path
from collections import defaultdict
from django.utils import timezone

# Setup Django
backend_path = Path(__file__).parent.parent / "backend"
sys.path.append(str(backend_path))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from apps.reviews.models import Campaign, Recommendation
from apps.systems.models import System, SystemSyncRequest

def generate_security_analyst_report(output_format="text", output_file=None):
    """
    Generates a professional access review report for executive and auditor review.
    Includes Trending Analysis (Persistent Risks).
    Persona: Senior Security Analyst
    """
    try:
        # 1. Fetch Campaigns for Trending
        try:
            current_campaign = Campaign.objects.latest('id')
            previous_campaign = Campaign.objects.filter(
                organization_id=current_campaign.organization_id
            ).exclude(id=current_campaign.id).order_by('-id').first()
        except Campaign.DoesNotExist:
            print("ERROR: No access review campaigns found in database.")
            return

        current_recs = Recommendation.objects.filter(campaign=current_campaign).select_related('reviewer', 'user')
        
        # 2. Systems Summary Data
        systems_reviewed = current_campaign.target_systems.all()
        system_stats = []
        total_identities = 0
        
        for system in systems_reviewed:
            sys_count = 0
            for r in current_recs:
                if r.matching_evidence and r.matching_evidence.get('system_name') == system.name:
                    sys_count += 1
            
            system_stats.append({
                'name': system.name,
                'count': sys_count,
                'status': 'VERIFIED' if sys_count > 0 or system.connector_type == 'DISCONNECTED' else 'DATA_MISSING'
            })
            total_identities += sys_count

        # 3. Group findings by identity
        user_risks = defaultdict(list)
        for rec in current_recs:
            system_name = rec.matching_evidence.get('system_name', 'Unknown')
            user_risks[rec.user.email].append({
                'name': rec.user.name,
                'email': rec.user.email,
                'system': system_name,
                'role': rec.access_level,
                'action': rec.ai_action,
                'evidence': rec.ai_citation,
                'reviewer': rec.reviewer.name if rec.reviewer else "UNASSIGNED"
            })

        # 4. Trending & Persistence Analysis
        persistent_risks = []
        if previous_campaign:
            prev_recs = Recommendation.objects.filter(campaign=previous_campaign, ai_action='REVOKE')
            prev_revokes_emails = set(prev_recs.values_list('user__email', flat=True))
            
            current_revokes = current_recs.filter(ai_action='REVOKE')
            for r in current_revokes:
                if r.user.email in prev_revokes_emails:
                    persistent_risks.append({
                        'identity': r.user.name,
                        'email': r.user.email,
                        'system': r.matching_evidence.get('system_name', 'Unknown'),
                        'first_flagged': previous_campaign.created_at
                    })

        # 5. Delinquency Tracking
        delinquent_reviewers = current_recs.filter(status='PENDING').values('reviewer__name', 'reviewer__email').distinct()
        pending_syncs = SystemSyncRequest.objects.filter(status='PENDING')

        if output_format == "text":
            print(f"\n===============================================================")
            print(f"INTERNAL ACCESS REVIEW REPORT - PRIVILEGED & CONFIDENTIAL")
            print(f"===============================================================")
            print(f"CAMPAIGN ID:   {current_campaign.id}")
            print(f"TITLE:         {current_campaign.name.upper()}")
            print(f"REPORT DATE:   {current_campaign.created_at.strftime('%Y-%m-%d %H:%M')}")
            print(f"PREPARED BY:   Senior Security Analyst (Identity Governance)")
            print(f"===============================================================\n")

            print(f"[ 1. EXECUTION SUMMARY ]")
            print(f"---------------------------------------------------------------")
            print(f"{'Target System':<30} | {'Identities':<12} | {'Status'}")
            print(f"{'-'*30}-+-{'-'*12}-+-{'-'*15}")
            for stats in system_stats:
                print(f"{stats['name']:<30} | {stats['count']:<12} | {stats['status']}")
            print(f"{'-'*30}-+-{'-'*12}-+-{'-'*15}")
            print(f"{'AGGREGATE POPULATION':<30} | {total_identities:<12} | VERIFIED")
            print(f"---------------------------------------------------------------\n")

            print(f"[ 2. TRENDING & PERSISTENCE ANALYSIS ]")
            print(f"Tracking security risks that have persisted across review periods.")
            print(f"---------------------------------------------------------------")
            if not persistent_risks:
                print("No persistent risks detected from previous review cycles.")
            else:
                print(f"WARNING: {len(persistent_risks)} un-remediated risks detected from last cycle.")
                print(f"{'Identity':<30} | {'System':<15} | {'First Flagged'}")
                print(f"{'-'*30}-+-{'-'*15}-+-{'-'*15}")
                for pr in persistent_risks:
                    print(f"{pr['identity']:<30} | {pr['system'][:15]:<15} | {pr['first_flagged'].strftime('%Y-%m-%d')}")
            print(f"---------------------------------------------------------------\n")

            # Risk Classification
            critical_findings = current_recs.filter(ai_action='REVOKE')
            print(f"[ 3. HIGH-RISK EXCEPTIONS & REMEDIATIONS ]")
            print(f"The following identities exhibit severe drift and require immediate revocation.")
            print(f"---------------------------------------------------------------")
            
            for email, risks in user_risks.items():
                criticals = [r for r in risks if r['action'] == 'REVOKE']
                if not criticals: continue
                
                first_rec = current_recs.filter(user__email=email, ai_action='REVOKE').first()
                risk_type = "IDENTITY_DRIFT"
                if first_rec and first_rec.matching_evidence:
                    reason = first_rec.matching_evidence.get('reason')
                    if reason == 'terminated_user': risk_type = "TERMINATED_USER_PERSISTENCE"
                    elif reason == 'orphan_account': risk_type = "ORPHAN_ACCOUNT_DETECTION"
                    elif reason == 'stale_account': risk_type = "INACTIVE_STALE_IDENTITY"

                print(f"IDENTITY:  {risks[0]['name']} ({email})")
                print(f"RISK TYPE: {risk_type}")
                print(f"EXCEPTIONS DETECTED:")
                for r in criticals:
                    print(f"  - System: {r['system']} | Entitlement: {r['role']}")
                    print(f"    Evidence: {r['evidence']}")
                print(f"ACTION:    REVOCATION MANDATED | ASSIGNED: {risks[0]['reviewer']}")
                print(f"---")

            # Service Account Matrix
            sa_recs = current_recs.filter(matching_evidence__user_type='SERVICE_ACCOUNT')
            print(f"\n[ 4. MACHINE IDENTITY & SERVICE ACCOUNT RISK MATRIX ]")
            print(f"Inventory and risk assessment for service accounts across cloud projects.")
            print(f"---------------------------------------------------------------")
            if not sa_recs.exists():
                print("No service accounts detected in the review scope.")
            else:
                print(f"{'Account Identity':<40} | {'System':<15} | {'Risk Level'}")
                print(f"{'-'*40}-+-{'-'*15}-+-{'-'*10}")
                for sa in sa_recs:
                    risk = "LOW"
                    if sa.matching_evidence.get('reason') == 'high_privilege_service_account': risk = "HIGH"
                    elif sa.matching_evidence.get('reason') == 'stale_account': risk = "MEDIUM"
                    
                    print(f"{sa.user.name[:40]:<40} | {sa.matching_evidence.get('system_name', 'Unknown')[:15]:<15} | {risk}")
            print(f"---------------------------------------------------------------\n")

            print(f"[ 5. MANAGEMENT ACTION REGISTRY (NON-RESPONDERS) ]")
            print(f"Review completion is currently blocked by the following stakeholders:")
            print(f"---------------------------------------------------------------")
            if not delinquent_reviewers.exists() and not pending_syncs.exists():
                print("No outstanding delinquencies detected.")
            else:
                for rev in delinquent_reviewers:
                    p_count = current_recs.filter(reviewer__email=rev['reviewer__email'], status='PENDING').count()
                    reviewer_name = rev['reviewer__name'] or "Unassigned"
                    print(f"MANAGER: {reviewer_name:<20} | PENDING REVIEWS: {p_count}")
                for psync in pending_syncs:
                    print(f"OWNER:   {psync.system.name:<20} | PENDING DATA REQUEST (Slack)")
            print(f"---------------------------------------------------------------\n")

            print(f"[ 6. INFORMATIONAL & LOW RISK ]")
            print(f"Identities validated as consistent with HRIS baseline: {current_recs.filter(ai_action='APPROVE').exclude(matching_evidence__reason='high_privilege_service_account').count()}")
            print(f"===============================================================")
            print(f"END OF ACCESS REVIEW REPORT")
            print(f"===============================================================\n")

        elif output_format == "csv":
            if not output_file:
                output_file = f"access_review_report_campaign_{current_campaign.id}.csv"
            
            with open(output_file, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['Type', 'Identity/System', 'Email/Status', 'Action/Value', 'Evidence/Date'])
                
                # Systems Summary
                writer.writerow(['--- SYSTEMS SUMMARY ---'])
                for stats in system_stats:
                    writer.writerow(['System', stats['name'], stats['status'], stats['count'], 'Verified'])
                
                # Persistence
                writer.writerow(['--- PERSISTENT RISKS ---'])
                for pr in persistent_risks:
                    writer.writerow(['Persistent', pr['identity'], pr['email'], pr['system'], pr['first_flagged']])

                # Findings
                writer.writerow(['--- FINDINGS ---'])
                for email, risks in user_risks.items():
                    for r in risks:
                        writer.writerow(['Finding', r['name'], r['email'], f"{r['action']} ({r['system']})", r['evidence']])
                
                # Non-Responders
                writer.writerow(['--- NON-RESPONDERS ---'])
                for rev in delinquent_reviewers:
                    pending_count = current_recs.filter(reviewer__email=rev['reviewer__email'], status='PENDING').count()
                    writer.writerow(['Manager', rev['reviewer__name'], rev['reviewer__email'], 'PENDING', pending_count])
            
            print(f"✅ CSV Access Review Report generated: {output_file}")

    except Exception as e:
        import traceback
        print(f"Critical error during report generation: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate high-fidelity access review reports.")
    parser.add_argument("--format", choices=["text", "csv"], default="text", help="Output format")
    parser.add_argument("--output", help="Output file path for CSV")
    args = parser.parse_args()
    
    generate_security_analyst_report(output_format=args.format, output_file=args.output)
