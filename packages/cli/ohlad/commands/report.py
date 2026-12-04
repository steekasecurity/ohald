import typer
from typing import Optional
from ohlad.client import OhladClient

def report_command(
    campaign_id: int = typer.Argument(..., help="ID of the campaign to generate a report for"),
    api_url: Optional[str] = typer.Option(None, help="API URL (optional)"),
):
    """
    Generate a professional security brief for an access review campaign.
    """
    client = OhladClient(api_url=api_url)
    try:
        data = client.get_report(campaign_id)
        
        # Format the professional output (reusing logic from script)
        campaign = data['campaign']
        print(f"\n===============================================================")
        print(f"INTERNAL ACCESS REVIEW REPORT - PRIVILEGED & CONFIDENTIAL")
        print(f"===============================================================")
        print(f"CAMPAIGN ID:   {campaign['id']}")
        print(f"TITLE:         {campaign['name'].upper()}")
        print(f"STATUS:        {campaign['status']}")
        print(f"PREPARED BY:   Senior Security Analyst (Identity Governance)")
        print(f"===============================================================\n")

        print(f"[ 1. EXECUTION SUMMARY ]")
        print(f"---------------------------------------------------------------")
        print(f"{'Target System':<30} | {'Identities':<12} | {'Status'}")
        print(f"{'-'*30}-+-{'-'*12}-+-{'-'*15}")
        for stats in data['system_stats']:
            print(f"{stats['name']:<30} | {stats['count']:<12} | {stats['status']}")
        print(f"{'-'*30}-+-{'-'*12}-+-{'-'*15}")
        print(f"{'AGGREGATE POPULATION':<30} | {data['total_identities']:<12} | VERIFIED")
        print(f"---------------------------------------------------------------\n")

        print(f"[ 2. TRENDING & PERSISTENCE ANALYSIS ]")
        print(f"---------------------------------------------------------------")
        if not data['persistent_risks']:
            print("No persistent risks detected from previous review cycles.")
        else:
            print(f"WARNING: {len(data['persistent_risks'])} un-remediated risks detected from last cycle.")
            print(f"{'Identity':<30} | {'System':<15} | {'First Flagged'}")
            print(f"{'-'*30}-+-{'-'*15}-+-{'-'*15}")
            for pr in data['persistent_risks']:
                print(f"{pr['identity']:<30} | {pr['system'][:15]:<15} | {pr['first_flagged'][:10]}")
        print(f"---------------------------------------------------------------\n")

        print(f"[ 3. HIGH-RISK EXCEPTIONS & REMEDIATIONS ]")
        print(f"---------------------------------------------------------------")
        if not data['system_revocations']:
            print("No mandatory revocations detected.")
        else:
            for system_name, revocations in data['system_revocations'].items():
                print(f"🚩 SYSTEM: {system_name.upper()}")
                for r in revocations:
                    print(f"  [!] REVOKE: {r['identity']} ({r['email']})")
                    print(f"      Entitlement: {r['role']}")
                    print(f"      Rationale:   {r['rationale']}")
                print(f"  ACTION REQUIRED: DEPROVISION MANDATED")
                print(f"  ---")

        print(f"\n[ 4. MANAGEMENT ACTION REGISTRY (NON-RESPONDERS) ]")
        print(f"---------------------------------------------------------------")
        if not data['delinquent_reviewers'] and not data['pending_syncs']:
            print("No outstanding delinquencies detected.")
        else:
            for rev in data['delinquent_reviewers']:
                print(f"MANAGER: {rev['name']:<20} | PENDING REVIEWS: {rev['count']}")
            for psync in data['pending_syncs']:
                print(f"OWNER:   {psync['system']:<20} | PENDING DATA REQUEST (Slack)")
        print(f"---------------------------------------------------------------\n")

        print(f"[ 5. INFORMATIONAL & LOW RISK ]")
        print(f"Identities validated as consistent with HRIS baseline: {data['low_risk_count']}")
        print(f"===============================================================")
        print(f"END OF ACCESS REVIEW REPORT")
        print(f"===============================================================\n")

    except Exception as e:
        typer.echo(f"Error generating report: {e}", err=True)
        raise typer.Exit(code=1)
