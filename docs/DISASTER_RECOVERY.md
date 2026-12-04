# Business Continuity & Disaster Recovery Playbook

This document defines the Disaster Recovery (DR) procedures, Recovery Point/Time Objectives, and cryptographic ledger validation commands for the **Ohlad** platform to guarantee security compliance and business continuity.

---

## 1. Recovery Objectives

| Metric | Target | Rationale |
| --- | --- | --- |
| **Recovery Point Objective (RPO)** | **4 hours** | Maximum tolerable window of database state/history loss before audit drift. |
| **Recovery Time Objective (RTO)** | **2 hours** | Maximum tolerable downtime before manual review fallbacks are triggered. |

---

## 2. Backup & Retention Policy

### A. Database backups (Persistent State)
* **Frequency:** Automated snapshots executed **every 4 hours** (matching RPO), with a complete transaction log dump shipped to a cold bucket hourly.
* **Storage Location:** Multi-region, write-once-read-many (WORM) S3 buckets with Object Lock enabled to mitigate ransomware/tampering.
* **Retention:** Maintain daily backups for **365 days** to comply with SOC2 audit-retention guidelines.

### B. Redis Cache Failover
* **Policy:** Redis only manages message queues (Celery broker) and rate-limiting states. In the event of a cluster failure, spin up a clean Redis container. Since no persistent state lives in Redis, no restore from snapshot is required.

---

## 3. Cryptographic Ledger Integrity Check

Ohlad records all critical deprovisioning, webhook triggers, and administrative actions on an internal SHA-256 chained audit log. If a database is compromised, an attacker might try to manually alter logs.

### Checking Ledger Consistency (CLI)
Enterprise admins can proactively verify the integrity of the audit chain using the Ohlad CLI:

```bash
# Triggers verification of the cryptographic audit chain
ohlad verify --ledger-integrity
```

**What this command does:**
1. Loads all database `AuditLog` instances ordered by timestamp.
2. Iterates through the chain, recalculating the SHA-256 hash of each record concatenated with the hash of the preceding record (`previous_hash`).
3. Flags any mismatch, highlighting the exact record ID where tampering occurred, alerting the security operations center (SOC).
