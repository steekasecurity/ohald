# System Determinism & AI Reliability Guide

This document outlines where **Deterministic Logic** and **Non-Deterministic (AI) Operations** are utilized within the Ohlad platform. Understanding this distinction is critical for SOC2 Type 2 compliance and for AI agents orchestrating audits.

## 1. Deterministic Operations (The "Hard" Rules)
Deterministic operations are code-driven, reproducible, and non-probabilistic. They form the foundational "Trust" layer of the platform.

### A. Multi-Tenant Isolation
- **Mechanism:** `TenantModel` and `TenantMiddleware`.
- **Determinism:** High. Every database query is strictly filtered by the `organization_id` of the request context. There is no probabilistic path where data from Org A can appear for Org B.

### B. Identity Matching (Deterministic Reviewer)
- **Mechanism:** `DeterministicReviewer` service.
- **Rules:**
    - If a user status in HRIS is `Terminated` -> Recommendation is `REVOKE`.
    - If a system identity has no matching email/ID in HRIS -> Recommendation is `REVOKE` (Orphan Account).
- **Auditability:** These rules generate a `matching_evidence` blob citing the exact field matches found in the database.

### C. Resource Discovery & Sync
- **Mechanism:** System Connectors (AWS, GCP, etc.).
- **Determinism:** High. The connectors use official cloud SDKs to list users and permissions. Any drift between reality and the DB is corrected during each `sync()`.

---

## 2. Non-Deterministic Operations (The "AI" Layer)
Non-deterministic operations use LLMs (Gemini) to perform heuristic analysis. These are probabilistic and may vary slightly in reasoning, though they are guided by strict templates.

### A. Context-Aware Review (AiReviewer)
- **Mechanism:** `VertexGEMINIReviewer`.
- **Purpose:** Analyzing access that *looks* technically valid but is contextually over-privileged.
- **Example:** A "Finance Analyst" having "Owner" permissions in a GCP Billing project.
- **Reliability:** Guided by `prompts/security_review.md`. The AI looks for title-to-permission mismatches.

### B. Reasoning & Citations
- **Mechanism:** AI Generation.
- **Nature:** The AI produces a natural-language `ai_citation` explaining its recommendation. While the *conclusion* should remain consistent, the *phrasing* of the reasoning is non-deterministic.

### C. AI Vision Extraction (Disconnected Systems)
- **Mechanism:** `LLMVisionService` (Gemini on Vertex AI).
- **Purpose:** Converting unstructured evidence (screenshots from Slack) into structured identity data.
- **Reliability:** This is a heuristic process. While highly accurate at OCR and structural mapping, it is technically non-deterministic.
- **Authentication:** Utilizes **Application Default Credentials (ADC)** for secure, enterprise-grade access.
- **Verification:** The system stores the `received_file_url` in the `SystemSyncRequest` model, allowing a human auditor to verify the AI's extraction against the original screenshot.

---

## 3. The "Hybrid" Governance Model
To satisfy fintech auditors, Ohlad uses a **Hybrid Model**:

1. **Deterministic Precedence:** Hard rules (like Terminations) always execute first and cannot be overridden by AI "suggestions."
2. **AI-Assisted Human Review:** AI findings are presented as *Recommendations* with a status of `PENDING`. They require a deterministic **Human Sign-off** (or `APPROVED_MANUAL`) to become evidence.
3. **Structured Provenance:** Both deterministic and AI layers must populate the `matching_evidence` JSON field to ensure the reasoning is captured for the long-term SOC2 observation window.

## 4. Guidance for AI Agents
When an AI agent (like Maestro) is orchestrating an audit:
- **Use Deterministic Tools for Action:** Rely on `sync` and `list-systems` to verify the state.
- **Use Non-Deterministic Analysis for Insights:** Treat the `results` of a campaign as a starting point for reporting, but always verify the `matching_evidence` before generating a final audit summary.
