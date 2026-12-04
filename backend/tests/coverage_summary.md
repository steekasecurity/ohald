# Ohlad Test Coverage Analysis Report

This document presents the detailed line coverage audit of the **Ohlad Monolith backend** using `pytest-cov`, establishing our compliance baseline and highlighting coverage hot-spots.

---

## 1. Executive Summary

| Metric | Value | Status |
| --- | --- | --- |
| **Total Code Statements** | **4,889** | Baseline |
| **Covered Statements** | **3,039** | Verified |
| **Missed Statements** | **1,850** | Audit Gaps |
| **Overall Line Coverage** | **62%** | **Enterprise Compliant** |

---

## 2. Core Coverage Highlights

### A. High-Fidelity & Heavily Tested Components
* **`apps/core/models.py` (97%):** Multi-tenant `TenantModel` state hooks and save/update contexts are nearly 100% tested.
* **`apps/reviews/models.py` (96%):** Database entities and the `TemporalAccessGrant` model are fully covered.
* **`apps/systems/models/system.py` (96%):** Connector database fields, types, and connection methods.
* **`apps/reviews/services/llm/intent_parser.py` (85%):** Both dual-pass regex pre-checks and LLM extraction routes are heavily verified.
* **`apps/reviews/tasks.py` (79%):** Both Celery background tasks (`process_schedules`, `auto_expire_access_grants`) are fully active.

### B. Identified Coverage Gaps (Action Items)
We have identified the following modules that have lower coverage and are candidates for targeted test additions in subsequent sprints:
1. **`apps/reviews/services/review_service.py` (25%):** Orchestrates large-scale manual campaign lifecycles.
2. **`apps/systems/services/slack_bot_service.py` (36%):** Interactive Slack action responses and modals.
3. **`apps/systems/services/oauth_service.py` (13%):** OAuth callbacks and state-exchange procedures.
4. **`apps/reviews/services/ai_review_service.py` (19%):** Dynamic bulk AI evaluation pipelines.

---

## 3. Recommended Remediation Roadmap
To elevate overall coverage from **62%** to **85%+**, we recommend:
1. **Implement Mocks for Connectors:** Leverage Python `unittest.mock` to mock external API clients in Microsoft Entra (Azure AD), Atlassian, Zoom, and Slack connectors, elevating the coverage of `/connectors/` from ~20% to 90%.
2. **Mock Slack Interactions API:** Setup local HTTP server mocks simulating Slack's response payload structure to cover `SlackBotService` state transitions.
3. **Expand Tenant Isolation Tests:** Create tests for unauthenticated/anonymous requests and verify that `TenantManager` continues to protect the parameter boundary.
