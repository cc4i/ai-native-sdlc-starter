---
slug: [feature-slug]
kind: spec
status: draft
# approved_by: <human name>  (set with status: approved, only on explicit human instruction)
# approved_on: YYYY-MM-DD
---

# Spec: [Feature / Improvement Name]

**Linked Intent**: [`YYYY-MM-DD-[feature-slug]-intent.md`](../intent/YYYY-MM-DD-[feature-slug]-intent.md)  
**Author**: [Architect / Product Owner / Agent]  
**Date**: [YYYY-MM-DD]  

---

## 1. Overview & Scope
*Summarize the functional and technical requirements derived from the approved intent artifact.*

- **Summary**: [High-level summary of what is being built]
- **Target Users**: [Personas and access tiers]
- **In Scope**: [List of capabilities included]
- **Out of Scope**: [List of capabilities excluded]

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: [Primary User Flow]
**As a** [user role]  
**I want to** [action / capability]  
**So that** [benefit / business value]  

#### Scenario 1.1: [Happy path title]
```gherkin
Given [preconditions, e.g., an authenticated user with active subscription]
When [user performs action, e.g., requests claims status for claim "CLM-1234"]
Then [expected outcome, e.g., system returns status "In Review" with timestamp]
And [side effect, e.g., audit log entry is recorded]
```

#### Scenario 1.2: [Error / Edge case title]
```gherkin
Given [precondition, e.g., an authenticated user]
When [invalid input or network error occurs, e.g., non-existent claim ID "CLM-9999"]
Then [expected error response, e.g., system returns 404 with error code "CLAIM_NOT_FOUND"]
And [no internal system details or stack traces are leaked]
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)
*Required for every design spec. Show components, trust boundaries, data stores, and external integrations.*

```mermaid
flowchart LR
    Client["Client Application"] -->|"HTTPS + Bearer JWT"| Gateway["API Gateway / Auth Guard"]
    Gateway -->|"Validated Request"| Service["Claims Service"]
    Service -->|"Read Claim"| Store[("Primary Database")]
    Service -->|"Append Event"| Audit[("Audit Log Store")]
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)
*Required whenever a flow involves multi-step orchestration, asynchronous jobs or webhooks, cross-service calls, retries/timeouts, or branching auth/error paths. For trivial single-hop CRUD already clear from 3.1, state `N/A: single-hop flow covered by Section 3.1`.*

```mermaid
sequenceDiagram
    autonumber
    actor Caller as "Client"
    participant Gateway as "API Gateway"
    participant Service as "Claims Service"
    participant DB as "Primary Database"
    participant Audit as "Audit Log"

    Caller->>Gateway: GET /api/v1/claims/{id}/status (Bearer JWT)
    Gateway->>Gateway: Validate JWT & claims:read scope
    alt Unauthorized or invalid token
        Gateway-->>Caller: 403 Forbidden (FORBIDDEN)
    else Authorized
        Gateway->>Service: Forward authenticated request
        Service->>DB: Fetch claim status by id & tenant
        alt Claim found
            DB-->>Service: Claim record (status, updatedAt)
            Service->>Audit: Record read audit event
            Service-->>Caller: 200 OK (ExamplePayload)
        else Claim not found
            DB-->>Service: Empty result
            Service-->>Caller: 404 Not Found (CLAIM_NOT_FOUND)
        end
    end
```

### 3.3 Data Models & Schemas
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "ExamplePayload",
  "type": "object",
  "properties": {
    "id": { "type": "string", "format": "uuid" },
    "status": { "type": "string", "enum": ["pending", "in_review", "approved", "rejected"] },
    "updatedAt": { "type": "string", "format": "date-time" }
  },
  "required": ["id", "status", "updatedAt"],
  "additionalProperties": false
}
```

### 3.4 API Contracts (REST / gRPC / Events)
- **Method & Route**: `GET /api/v1/claims/{id}/status`
- **Auth**: Bearer JWT (`scopes: ["claims:read"]`)
- **Rate Limit**: 50 req/sec per tenant

---

## 4. Alternatives Considered & Trade-Offs
*Document non-trivial architectural options evaluated before committing to the design above (up to 3 options). Never leave empty once authored.*

1. **[Rejected Option Name]**: [Brief summary of alternative architecture, storage, or protocol].
   - [Rejected by author: concrete trade-off or failure risk explaining why this option was declined].

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| [External API timeout or schema drift] | [Service degradation or blocked deploy] | [Timeout, circuit breaker, or backward-compatible parser] |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Authentication & Access Control**: RBAC/ABAC verified on all routes.
- [ ] **Input Validation**: Strict schema enforcement; reject unknown fields.
- [ ] **PII & Logging**: Ensure zero sensitive or credit card/health data logged.
- [ ] **Performance SLA**: Response time under 200ms at 95th percentile.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [ ] PASSED by `adversarial-review` (stateless Goldfish review; bounded max 2 passes)
- **Sign-off**: [ ] Approved by <approved_by> on <approved_on> (mirrors front matter)
- **Ready for Stage 2b (Plan)**: `docs/plans/YYYY-MM-DD-[feature-slug]-plan.md` (multi-phase work: `-phase-N.md`)
