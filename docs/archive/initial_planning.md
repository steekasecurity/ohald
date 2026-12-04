# **Project Context: AI-Powered Access Review (Monolith)**

## **1\. Project Overview**

We are building a **Monolithic Repository** containing both the backend and frontend for an **AI-Powered Access Review** platform.

* **Backend:** Python/Django system that automates enterprise access reviews, integrates with external systems (HRIS, SaaS), and provides AI-driven insights.  
* **Frontend:** A **React Native** application (generated via Lovable) that consumes the backend API.

**Core Philosophy:** "No time from employees." Automation, security, and AI-driven insights are the primary goals.

## **2\. Technology Stack**

### **Backend**

* **Language:** Python 3.12+  
* **Framework:** Django 5.x  
* **API:** Django REST Framework (DRF)  
* **Database:** PostgreSQL (Production), SQLite (Dev)  
* **Security:** cryptography (Field Encryption), PyJWT (Auth).  
* **Configuration:** django-environ  
* **Testing:** pytest, pytest-django, pytest-mock, factory\_boy

### **Frontend**

* **Framework:** React Native (Lovable)  
* **Language:** TypeScript/JavaScript  
* **State Management:** TanStack Query (typical for Lovable) or Redux  
* **Communication:** REST API (consuming the Django Backend)

## **3\. Architecture & Code Structure**

The repository is structured as a **Monolith** with a clear separation between the backend logic and the frontend mobile/web application.

### **Directory Structure**

repo-root/  
├── backend/                \# Django Project Root  
│   ├── manage.py  
│   ├── pyproject.toml  
│   ├── config/             \# Django Settings & URL Root  
│   └── apps/               \# Functional Domains (Service Layer Pattern)  
│       ├── core/  
│       ├── users/  
│       ├── systems/  
│       ├── reviews/  
│       └── audit/  
│  
└── frontend/               \# React Native Project Root  
    ├── package.json  
    ├── app.json  
    ├── src/  
    └── assets/

### **Backend Clean Code Standards (Strict Enforcement)**

1. **Service Layer Pattern (Mandatory):**  
   * **Views (views.py):** ONLY handle HTTP requests, input validation (via Serializers), and calling Services. **NO business logic** allowed in Views.  
   * **Services (services.py):** Contain all business logic. Pure Python classes/functions where possible. This isolates logic, making it easier for AI to test and refactor.  
   * **Models (models.py):** Data definitions and relationships only. Avoid "Fat Models" with complex business methods.  
2. **Type Hinting:** All function signatures must have Python type hints.  
3. **Docstrings:** All modules, classes, and public methods must have Google-style docstrings.  
4. **Linting:** Adhere to PEP 8 standards.

## **4\. Security & Secrets Management Strategy**

Security is a functional requirement, not an afterthought.

1. **Environment Variables:**  
   * Use django-environ to load configuration.  
   * **Startup Validation:** The app must fail to start if critical keys (SECRET\_KEY, DB\_URL, FIELD\_ENCRYPTION\_KEY) are missing.  
   * **Rule:** NEVER commit .env files or hardcode secrets.  
2. **Field-Level Encryption (Secrets Management):**  
   * The System model stores sensitive credentials (API Keys, Client Secrets).  
   * **Requirement:** You must implement a custom EncryptedTextField or use a library to encrypt these specific columns at rest.  
   * **Key Management:** Encryption keys must be injected via environment variables, not stored in the codebase.  
3. **Authentication & Authorization:**  
   * **Auth:** JWT (JSON Web Tokens).  
   * **RBAC:** Implement robust permission checks based on the User Model's role and permissions fields.  
   * **Multi-tenancy:** The User model includes organizationId. All queries must filter by organizationId where applicable to ensure data isolation.  
4. **Audit Logging:**  
   * State-changing actions (Create/Update/Delete) on Systems, Campaigns, and Recommendations must trigger an entry in the AuditLog.  
   * Use Django Signals or explicit calls in the Service Layer to guarantee coverage.

## **5\. Domain Specifications & Data Models (Backend)**

### **A. Apps/Users**

* **Model:** User  
  * id: UUID (Primary Key)  
  * email: String (Unique)  
  * name: String  
  * role: Enum (GLOBAL\_ADMIN, COMPANY\_ADMIN, ANALYST)  
  * organization\_id: UUID (Nullable \- null for Global Admin)  
  * permissions: JSONField (List of strings)  
  * is\_active: Boolean  
* **Auth Response:** Login endpoint must return the User object (including role/orgId) alongside the JWT.

### **B. Apps/Systems**

* **Model:** System  
  * name, type (Enum), status (Enum), last\_sync  
  * credentials: **EncryptedTextField** (Stores JSON of keys/secrets)  
  * is\_system\_of\_truth: Boolean  
  * config: JSONField (API endpoints, etc.)  
* **Service:** SystemConnectorService (Handles connection testing and syncing).

### **C. Apps/Reviews**

* **Model:** Campaign  
  * name, target\_systems, total\_users, status, metrics (JSON)  
* **Model:** Recommendation  
  * campaign (FK), user\_id, access\_level  
  * ai\_action: Enum (REVOKE, DOWNGRADE, GRANT)  
  * ai\_citation: TextField (Reasoning)  
  * status: Enum (PENDING, APPROVED\_AI, APPROVED\_MANUAL, REJECTED)  
* **Service:** ReviewService (Handles bulk actions like approve\_all).

### **D. Apps/Audit**

* **Model:** AuditLog  
  * timestamp, event\_type, actor\_id, target\_resource, outcome, metadata  
* **Model:** Webhook  
  * url, events (List of subscribed events)  
* **Service:** NotificationService (Dispatches real-time alerts to Slack/Teams via webhooks).

## **6\. Testing Strategy & Quality Assurance**

We follow a strict **Test Pyramid** approach. The codebase must be inherently testable, facilitated by the Service Layer pattern.

### **A. Testing Stack**

* **Runner:** pytest (preferred over Django's default runner).  
* **Plugins:** pytest-django, pytest-mock, pytest-cov, pytest-factoryboy.  
* **Fixtures:** Use factory\_boy for creating test data (Users, Systems, Campaigns) instead of raw JSON fixtures.

### **B. Test Architecture**

Tests should mirror the application structure within a root tests/ directory:

backend/tests/  
├── conftest.py             \# Global fixtures (API client, admin user)  
├── factories.py            \# FactoryBoy definitions (UserFactory, SystemFactory)  
├── unit/  
│   ├── test\_services.py    \# Core business logic tests  
│   ├── test\_models.py      \# Edge cases in models/methods  
│   └── test\_serializers.py \# Validation logic tests  
└── integration/  
    ├── test\_views.py       \# API Endpoint tests (Backend E2E)  
    └── test\_flows.py       \# Complex multi-step workflows

### **C. Requirements by Test Type**

#### **1\. Unit Testing (Service Layer Focus)**

* **Target:** services.py, serializers.py, utility functions.  
* **Goal:** Verify business logic branches in isolation.  
* **Database Usage:** Minimize where possible, but pytest.mark.django\_db is acceptable for service tests that perform complex queries.  
* **Coverage Requirement:** Business logic branches (especially in Services) must have near 100% test coverage.

#### **2\. Mocks & External Dependencies**

* **Strict Rule:** **NO external network calls** allowed during tests. Any test hitting a real URL is considered a failed test design.  
* **Tooling:** Use pytest-mock (the mocker fixture) to patch external calls.  
* **Scenario:** When testing the SystemConnectorService:  
  * Mock the requests.post or third-party SDK call.  
  * Test **Success** (e.g., 200 OK returns correct data structure).  
  * Test **Failure** (e.g., 401 Unauthorized, 500 Server Error raises appropriate internal exceptions).  
  * Test **Timeout** (Verify graceful handling).

#### **3\. End-to-End (Integration) Testing**

* **Target:** views.py, urls.py, Middleware, Permissions.  
* **Tooling:** Django REST Framework's APIClient.  
* **Scope:** Test the full request cycle: URL \-\> View \-\> Service \-\> DB \-\> Serializer \-\> Response.  
* **Security Testing (Crucial):** Every endpoint must have explicit test cases for:  
  * **Unauthenticated Access:** Verify 401 Unauthorized.  
  * **Unauthorized Access:** Verify 403 Forbidden (e.g., Analyst user trying to create a System).  
  * **Cross-Tenant Isolation:** Verify User A cannot access User B's organization data.  
* **Data Consistency:** Verify that side effects (like Audit Log creation) occur after a successful API call.

## **7\. Implementation Workflow for AI Agent**

When generating code, follow this sequence:

1. **Define Model:** Create the model in models.py.  
2. **Migration:** Generate the migration file (instruction only).  
3. **Service:** Write the business logic in services.py.  
4. **Serializer:** Create DRF serializers in serializers.py.  
5. **View:** Create the ViewSet/View in views.py (call the Service).  
6. **URL:** Register the route in urls.py.  
7. **Test:** Write a pytest test case for the Service ensuring logic coverage.

## **8\. Initial Scaffold Commands**

\# Setup  
python \-m venv venv  
source venv/bin/activate  
pip install django djangorestframework django-environ psycopg2-binary cryptography pyjwt pytest pytest-django pytest-mock pytest-factoryboy

\# Project Init  
mkdir backend frontend  
cd backend  
django-admin startproject config .  
mkdir apps  
touch apps/\_\_init\_\_.py  
django-admin startapp core apps/core  
django-admin startapp users apps/users  
django-admin startapp systems apps/systems  
django-admin startapp reviews apps/reviews  
django-admin startapp audit apps/audit

## **9\. Git Workflow & Agent Protocol (Mandatory)**

To facilitate code review and maintain a clean history, the AI agent must strictly follow an **Atomic, Sequenced Merge Request (MR)** strategy. Large, monolithic code dumps are forbidden.

### **A. Atomic Change Rule**

* **Scope:** Each MR must address **one** specific task.  
* **Stack separation:** Clearly distinguish between backend and frontend tasks in the branch name.  
* **Size:** Changes should be the "smallest possible functional unit."  
* **Independence:** If Feature B depends on Feature A, Feature A must be committed and merged (or at least stable in its own branch) before Feature B is started.

### **B. Branching Convention**

* **Main Branch:** main  
* **Pattern:** type/stack-domain-description  
* **Examples:**  
  * feat/be-users-model (Backend User Model)  
  * feat/fe-login-screen (Frontend Login Screen)  
  * fix/be-jwt-expiry  
  * test/be-reviews-coverage

### **C. The Workflow Loop**

For every functional requirement, the agent must:

1. **Plan:** Break the requirement into atomic steps (e.g., Step 1: BE Model, Step 2: BE Service, Step 3: FE API Client).  
2. **Branch:** Create a new branch for the *current* step using the naming convention.  
3. **Code:** Implement the changes following Clean Code standards.  
4. **Test:** Run relevant tests locally to ensure no regressions.  
5. **Commit:** Use strict Conventional Commits (e.g., feat(users): add role field to user model).  
6. **Stop/Push:** Push the code and await confirmation before proceeding to the next sequential step.