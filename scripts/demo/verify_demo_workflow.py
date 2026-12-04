import requests
import json
import uuid

# Configuration
API_URL = "http://localhost:8000"
EMAIL = "admin@steekasecurity.demo"
PASSWORD = "OhladDemo!2026"

def test_workflow():
    session = requests.Session()
    
    # 1. Login
    print(f"Logging in as {EMAIL}...")
    login_url = f"{API_URL}/api/users/login/"
    resp = session.post(login_url, json={"email": EMAIL, "password": PASSWORD})
    if resp.status_code != 200:
        print(f"Login failed: {resp.text}")
        return
    
    token = resp.json()["data"]["token"]
    session.headers.update({"Authorization": f"Bearer {token}"})
    print("Login successful.")

    # 2. List Systems
    print("\nListing Systems...")
    resp = session.get(f"{API_URL}/api/systems/")
    systems = resp.json()
    for s in systems:
        print(f"- ID {s['id']}: {s['name']} ({s['connector_type']})")

    # 3. Create Disconnected System
    print("\nAdding Fidelity-Disconnected...")
    resp = session.post(f"{API_URL}/api/systems/", json={
        "name": "Fidelity-Disconnected",
        "type": "SAAS",
        "connector_type": "DISCONNECTED",
        "system_owner_email": "taylor.owner@steekasecurity.demo",
        "credentials": "{}",
        "status": "ACTIVE"
    })
    if resp.status_code == 201:
        fidelity = resp.json()
        print(f"Created Fidelity: ID {fidelity['id']}")
    else:
        print(f"Failed to create Fidelity: {resp.text}")
        return

    # 4. Start Global Review
    print("\nInitiating Global Review (All Systems)...")
    all_ids = [s['id'] for s in systems if s['status'] == 'ACTIVE']
    all_ids.append(fidelity['id'])
    
    resp = session.post(f"{API_URL}/api/campaigns/start/", json={
        "name": "E2E Final Demo Review",
        "system_ids": all_ids
    })
    if resp.status_code == 201:
        campaign = resp.json()
        print(f"Campaign Started: ID {campaign['id']}")
    else:
        print(f"Failed to start review: {resp.text}")

if __name__ == "__main__":
    test_workflow()
