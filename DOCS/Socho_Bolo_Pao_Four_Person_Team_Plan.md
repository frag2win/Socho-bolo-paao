# Socho Bolo Pao — Four-Person Backend and Feature Ownership Plan

**Project:** Socho Bolo Pao — AI Voice Agent for Appointment Scheduling  
**Repository:** https://github.com/frag2win/Socho-bolo-paao  
**Team:** Shubham, Kushal, Sumit, Yash  
**Execution window:** 10 hours  
**Architecture:** Modular monolith with independently testable feature modules

---

## 1. Purpose

This document combines the backend-scaffolding plan and the parallel feature-development plan into one four-person execution model.

The objective is to let all four developers work in parallel without making one person's feature dependent on another person's unfinished implementation.

The team will establish a small set of shared contracts first. After that, each developer owns a clearly separated module and can build against interfaces and mocks.

**Non-negotiable rule:** A feature must be buildable, runnable, and testable without another teammate's feature being implemented, running, or merged.

Examples:

- Scheduling must work without RAG, MCP, handoff, or the voice interface.
- RAG must work without scheduling, MCP, or handoff.
- MCP must work without RAG or scheduling internals.
- Handoff must work without MCP, RAG, or the voice agent.
- Voice orchestration must work against fake implementations of all feature interfaces.

The final application composes these modules through the voice orchestrator. This is a modular monolith, not a microservices project.

## 2. Team ownership at a glance

| Developer | Primary ownership | Secondary responsibility | Must not depend on |
|---|---|---|---|
| **Shubham** | Backend foundation, shared contracts, dependency injection, voice orchestration and integration | Architecture checks, integration coordination, release verification | Internal implementation of scheduling, RAG, MCP, or handoff |
| **Kushal** | Scheduling and calendar module | Appointment persistence, booking safety, authorization for appointment operations | Voice agent, RAG, MCP, handoff |
| **Sumit** | Knowledge base and RAG module | Retrieval evaluation, grounded-answer evidence and fallback signals | Scheduling, MCP, handoff |
| **Yash** | MCP integration and human-handoff module | MCP server, handoff persistence, integration failure tests | RAG, scheduling internals, voice internals |

### Ownership boundaries

- Shubham owns the **composition layer**, not the business logic of every feature.
- Kushal owns all scheduling rules and appointment persistence.
- Sumit owns knowledge ingestion/retrieval and evidence results.
- Yash owns the MCP server/adapter and human-handoff ticket workflow.
- Each owner writes and maintains their own module tests.
- Cross-cutting interface changes require agreement before implementation.

If workload becomes uneven, assist with tests, documentation, or review without taking over another developer's private module.

---

## 3. Shared architecture

```text
                         Caller
                           |
                           v
                  LiveKit Voice Session
                           |
                           v
                Shubham: Voice Orchestrator
                           |
                  Shared public contracts
                           |
       +-------------------+-------------------+
       |                   |                   |
       v                   v                   v
  Scheduling            Knowledge             MCP
   Kushal                 Sumit               Yash
       |                   |                   |
       v                   v                   v
 Calendar adapter       KB / Retriever      MCP Server
       |
       |
       +-------------------------------------------+
                                                   |
                                                   v
                                         Human Handoff — Yash

       Shared foundation — Shubham:
       contracts, config, DI, errors, logging,
       lifecycle, test fixtures, architecture checks
```

The diagram shows ownership and composition, not direct dependencies between feature implementations.

**Only the orchestrator should compose the feature modules.** Feature modules must not import one another's private code or directly access one another's databases.

---

# 4. Individual responsibility documents

## Developer 1 — Shubham

### Main objective

Create the backend foundation and voice orchestration layer so the other three developers can implement their modules independently.

### A. Backend scaffold

- [ ] Audit the existing `agent/` backend before changing it.
- [ ] Establish the agreed backend package structure.
- [ ] Create shared Pydantic v2 contracts.
- [ ] Create common `ToolResult` and `ToolError` models.
- [ ] Create `RequestContext` and correlation ID handling.
- [ ] Establish centralized typed configuration.
- [ ] Establish dependency injection/container or factory functions.
- [ ] Establish consistent exception and error serialization.
- [ ] Establish structured logging.
- [ ] Establish application lifecycle and startup/shutdown boundaries.
- [ ] Establish test fixtures and fake service implementations.
- [ ] Add architecture tests that prevent cross-feature private imports.

### B. Voice and orchestration

- [ ] Preserve the existing LiveKit agent and its working configuration.
- [ ] Separate LiveKit session lifecycle from conversation orchestration.
- [ ] Keep tool registration in a clear integration boundary.
- [ ] Define the orchestrator against interfaces, not concrete implementations.
- [ ] Implement tool routing using fake implementations first.
- [ ] Require explicit user confirmation before booking.
- [ ] Handle successful and failed `ToolResult` responses.
- [ ] Avoid reporting a failed tool call as success.
- [ ] Add safe fallback behavior when an optional module is unavailable.

### C. Integration and release

- [ ] Maintain the shared interface contract document.
- [ ] Review integration PRs for dependency violations.
- [ ] Integrate real implementations through their public interfaces.
- [ ] Run backend regression and architecture tests.
- [ ] Verify the existing voice and booking journey remains intact.
- [ ] Coordinate final smoke tests and release readiness.

### Deliverables

1. Backend architecture audit.
2. Shared contracts package.
3. Dependency injection foundation.
4. Central configuration and error handling.
5. Voice orchestrator using interfaces.
6. Fake implementations for local orchestration tests.
7. Architecture tests and backend developer instructions.

### Must not do

- Do not implement scheduling SQL or calendar business rules.
- Do not implement RAG retrieval.
- Do not implement MCP server internals.
- Do not implement handoff persistence.
- Do not make the orchestrator import feature-private modules.

---

## Developer 2 — Kushal

### Main objective

Own the complete scheduling domain independently, including calendar interaction, appointment validation, and safe booking mutations.

### A. Existing implementation audit

- [ ] Inspect `calendar_client.py` and current scheduling tools.
- [ ] Understand current timezone, working hours, slot duration, and availability rules.
- [ ] Preserve working Google Calendar behavior.
- [ ] Identify race conditions and missing validation.
- [ ] Report any existing behavior that cannot safely be preserved.

### B. Scheduling module

- [ ] Implement a standalone scheduling service.
- [ ] Define typed availability and booking requests.
- [ ] Define typed appointment responses.
- [ ] Keep Google Calendar access behind a provider adapter.
- [ ] Validate business hours and appointment duration.
- [ ] Normalize timestamps and timezone handling.
- [ ] Recheck availability immediately before creating a booking.
- [ ] Return stable error codes for conflicts and provider failures.
- [ ] Support idempotency for booking mutations where feasible.
- [ ] Prevent duplicate and overlapping bookings.

### C. Appointment safety and authorization

- [ ] Enforce authorization on protected appointment reads and mutations.
- [ ] Do not treat appointment ID alone as proof of ownership.
- [ ] Reject requests without the required verified actor context.
- [ ] Keep verification policy at the backend boundary.
- [ ] Use safe demo verification only if clearly documented as demo-grade.
- [ ] Do not expose another caller's appointment details.

### D. Optional scheduling features

Only after the existing booking path is stable:

- [ ] Appointment lookup.
- [ ] Cancellation.
- [ ] Rescheduling.
- [ ] Preserve the old appointment if a reschedule attempt fails.

### Acceptance tests

- [ ] Available slot is returned correctly.
- [ ] Unavailable slot is rejected.
- [ ] Booking succeeds after valid confirmation reaches the service.
- [ ] Duplicate request does not create duplicate booking.
- [ ] Overlapping booking is rejected.
- [ ] Timezone and business-hour rules are respected.
- [ ] Unauthorized access is rejected.
- [ ] Calendar timeout returns a controlled failure.
- [ ] Scheduling tests run without voice, RAG, MCP, or handoff.

### Deliverables

1. Scheduling service and public interface implementation.
2. Calendar provider adapter.
3. Appointment validation and persistence logic.
4. Authorization checks for appointment operations.
5. Unit and integration tests with a fake calendar provider.
6. Setup notes for Google Calendar credentials.

### Must not do

- Do not import the voice agent.
- Do not call RAG or MCP.
- Do not write handoff tickets directly.
- Do not require the frontend to test scheduling logic.

---

## Developer 3 — Sumit

### Main objective

Build a standalone knowledge retrieval module that returns evidence from approved business information and supports grounded answers.

### A. Knowledge source

- [ ] Create and maintain `knowledge/kb.md`.
- [ ] Organize approved business information into clear sections.
- [ ] Include services, business hours, policies, and FAQs.
- [ ] Include source/version metadata where useful.
- [ ] Avoid adding unverified business facts.
- [ ] Define how the knowledge source is loaded and refreshed.

### B. Retrieval module

- [ ] Implement a standalone `KnowledgeService`.
- [ ] Define a typed query request and evidence response.
- [ ] Implement lexical retrieval first for the small hackathon corpus.
- [ ] Return relevant passages and source identifiers.
- [ ] Add a retrieval threshold or evidence sufficiency rule.
- [ ] Return an explicit no-evidence result when nothing relevant is found.
- [ ] Keep retrieval separate from LLM response generation.
- [ ] Avoid making RAG depend on the scheduling module or MCP server.

Embeddings or a vector database are optional. Add them only if the small lexical baseline is insufficient and there is time to test the improvement.

### C. Grounding and evaluation support

- [ ] Provide evidence in a format the voice orchestrator can consume.
- [ ] Distinguish retrieved evidence from generated language.
- [ ] Define behavior for empty, weak, or conflicting evidence.
- [ ] Create a small evaluation set of known questions and expected sources.
- [ ] Test unsupported questions and abstention behavior.
- [ ] Ensure the agent can say it does not have verified information.

### Acceptance tests

- [ ] Known question returns the relevant evidence.
- [ ] Unknown question returns no-evidence.
- [ ] Irrelevant passages are not presented as supporting evidence.
- [ ] Conflicting or missing information is handled safely.
- [ ] Malformed and empty queries are handled.
- [ ] RAG tests run without scheduling, MCP, handoff, or LiveKit.

### Deliverables

1. Knowledge source file.
2. Knowledge retrieval service and interface implementation.
3. Evidence/result schemas.
4. Retrieval evaluation dataset.
5. Unit tests and a standalone demo script.
6. Documentation explaining source updates and retrieval behavior.

### Must not do

- Do not book appointments.
- Do not call scheduling internals.
- Do not require MCP to retrieve knowledge.
- Do not put voice-agent prompt orchestration inside the retrieval service.

---

## Developer 4 — Yash

### Main objective

Implement a real MCP integration and an independently persistent human-handoff workflow.

These are two separate modules owned by the same developer. Neither should depend on the other.

### A. MCP server

- [ ] Inspect the installed LiveKit Agents version and its supported `MCPToolset` API.
- [ ] Choose a supported MCP transport.
- [ ] Implement a standalone MCP server.
- [ ] Expose read-only business information tools:
  - `get_business_hours`
  - `get_service_information`
  - `get_provider_information`
- [ ] Define and validate tool input/output schemas.
- [ ] Return structured results.
- [ ] Test the MCP server independently of LiveKit.
- [ ] Provide the adapter/configuration required for Shubham to connect it through `MCPToolset`.
- [ ] Handle server timeout and unavailable states.
- [ ] Keep MCP tools separate from appointment mutations.

### B. Human handoff

- [ ] Implement a standalone handoff service.
- [ ] Define a typed handoff request.
- [ ] Persist handoff tickets in its own repository/table.
- [ ] Capture session ID, reason, summary, pending action, and appointment reference where available.
- [ ] Return a unique ticket ID.
- [ ] Persist the ticket before reporting success.
- [ ] Handle persistence failure honestly.
- [ ] Do not claim live telephone transfer unless it exists.

### C. Failure isolation and test support

- [ ] Test MCP server unavailable.
- [ ] Test invalid MCP arguments.
- [ ] Test malformed MCP responses.
- [ ] Test handoff persistence success and failure.
- [ ] Ensure handoff works without RAG or MCP.
- [ ] Ensure MCP works without handoff or RAG.
- [ ] Document how to run each module independently.

### Acceptance tests

- [ ] MCP server starts independently.
- [ ] MCP tools return the expected structured data.
- [ ] LiveKit `MCPToolset` can connect using the supported installed API.
- [ ] At least one real MCP tool can be invoked through the integrated agent.
- [ ] Handoff ticket is persisted and returns a reference.
- [ ] Failed persistence is not reported as successful handoff.
- [ ] MCP and handoff tests run without the voice agent or scheduling module.

### Deliverables

1. Standalone MCP server.
2. MCP tool schemas and implementation.
3. LiveKit MCP adapter/configuration notes.
4. Handoff service and persistence implementation.
5. Unit/integration tests.
6. Separate run instructions for MCP and handoff.

### Must not do

- Do not implement RAG.
- Do not import scheduling's private repository or service.
- Do not make MCP a dependency of handoff.
- Do not make handoff a dependency of MCP.
- Do not bypass appointment authorization.

---

# 5. Shared contracts — first 30 minutes

**All four developers participate. Shubham coordinates the final contract definitions.**

Do not start independent implementations until these interfaces are agreed.

### Common result

```python
from typing import Any
from pydantic import BaseModel


class ToolError(BaseModel):
    code: str
    message: str
    retryable: bool = False


class ToolResult(BaseModel):
    ok: bool
    data: dict[str, Any] | None = None
    error: ToolError | None = None
```

### Request context

```python
from pydantic import BaseModel


class RequestContext(BaseModel):
    request_id: str
    session_id: str | None = None
    caller_id: str | None = None
    locale: str = "en"
```

Do not interpret `caller_id` as proof of identity. Protected scheduling operations must receive a separately verified actor context or equivalent authorization result.

### Public interfaces to freeze

| Module | Public methods | Owner |
|---|---|---|
| Scheduling | `check_availability`, `create_booking` | Kushal |
| Knowledge | `search` | Sumit |
| MCP | MCP tools and adapter lifecycle | Yash |
| Handoff | `create_ticket` | Yash |
| Orchestration | tool selection, confirmation, result handling | Shubham |

Use typed Pydantic request/response models and Python Protocols or ABCs. Avoid untyped dictionaries as the primary internal interface.

---

# 6. Shared repository structure

Adapt the current repository incrementally. Do not move working code just to match a diagram.

```text
agent/
├── app/
│   ├── core/                   # Shubham
│   │   ├── config.py
│   │   ├── logging.py
│   │   ├── errors.py
│   │   └── lifecycle.py
│   │
│   ├── contracts/              # Shubham coordinates; all agree
│   │   ├── common.py
│   │   ├── context.py
│   │   ├── scheduling.py
│   │   ├── knowledge.py
│   │   ├── handoff.py
│   │   └── mcp.py
│   │
│   ├── dependencies/           # Shubham
│   │   └── container.py
│   │
│   ├── voice/                  # Shubham
│   │   ├── agent.py
│   │   ├── orchestrator.py
│   │   └── tools.py
│   │
│   ├── features/
│   │   ├── scheduling/         # Kushal
│   │   ├── knowledge/          # Sumit
│   │   ├── mcp/                # Yash
│   │   └── handoff/            # Yash
│   │
│   └── infrastructure/
│       ├── calendar/           # Kushal
│       ├── database/           # Owner per feature; shared conventions
│       └── observability/      # Shubham coordinates
│
├── knowledge/                  # Sumit
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contracts/
│   └── architecture/
├── pyproject.toml
├── uv.lock
└── README.md
```

---

# 7. Ten-hour execution schedule

The schedule deliberately overlaps work. Shubham must not build the entire scaffold before the others begin. Only the shared contracts and minimal test conventions are frozen first.

| Time | Shubham | Kushal | Sumit | Yash |
|---|---|---|---|---|
| 00:00–00:30 | Coordinate audit and freeze contracts | Audit calendar/scheduling and agree contract | Audit KB needs and agree contract | Audit MCP/handoff requirements and agree contracts |
| 00:30–02:00 | Core config, errors, DI skeleton; voice runs with fake tools | Extract and stabilize scheduling service | Build KB source and standalone retrieval baseline | Build MCP server skeleton and handoff schema/storage foundation |
| 02:00–04:00 | Voice orchestrator and fake service adapters | Availability, validation, booking safety and tests | Retrieval evidence, abstention and evaluation tests | MCP tools and independent tests; handoff persistence and tests |
| 04:00–05:30 | Connect orchestration to stable interfaces; prepare MCP integration boundary | Test scheduling independently; optional lookup if core is stable | Finish RAG acceptance tests and document interface | Connect MCP through supported `MCPToolset`; test handoff independently |
| 05:30–06:30 | Add handoff invocation and confirmation flow using interfaces | Authorization and duplicate/conflict protection | Verify RAG isolation and edge cases | Finish handoff tool contract and MCP failure handling |
| 06:30–07:30 | Integration tests with fakes and real adapters | Calendar failure and unauthorized-access tests | RAG failure and unsupported-question tests | MCP unavailable and handoff persistence-failure tests |
| 07:30–08:30 | Compose modules; architecture checks; integration coordination | Integrate scheduling adapter | Integrate knowledge adapter | Integrate MCP and handoff adapters |
| 08:30–09:30 | Voice demo and regression | Booking/security demo | Grounded FAQ/abstention demo | MCP/handoff demo |
| 09:30–10:00 | Final release verification | Final scheduling smoke test | Final retrieval smoke test | Final MCP/handoff smoke test |

### Schedule rule

If an implementation is late, the owner must continue against the agreed interface. Other developers use the mock. Do not block the entire team waiting for a branch.

---

# 8. Mock-first parallel development

Every developer must provide a fake implementation or fixture matching the real contract.

| Owner | Mock/fake required |
|---|---|
| Shubham | Fake scheduling, knowledge, MCP and handoff tools for orchestrator tests |
| Kushal | Fake calendar provider |
| Sumit | Static KB fixture and deterministic retrieval fixture |
| Yash | Local MCP test server/fixture and temporary handoff repository |

Examples:

- Shubham can test a booking conversation without Google Calendar.
- Kushal can test booking logic without LiveKit.
- Sumit can test retrieval without an LLM or calendar.
- Yash can test MCP without the voice agent and handoff without RAG.

A mock must follow the same schema and error contract as the real implementation.

---

# 9. Git workflow and ownership

Use one branch per workstream:

```text
main
├── feat/backend-foundation-orchestrator
├── feat/scheduling
├── feat/knowledge-rag
└── feat/mcp-handoff
```

### Rules

1. `main` must remain runnable.
2. No direct commits to `main` during parallel implementation.
3. Each owner commits only their owned module unless the team agrees otherwise.
4. Shared contract changes require review by all affected owners.
5. Do not import another feature's private implementation.
6. Do not use another developer's unfinished branch as a dependency.
7. Each PR must include tests and setup notes.
8. Merge small, working changes frequently.
9. Run regression tests after every integration.
10. Never force-push shared branches.

Suggested commit prefixes:

- `feat:`
- `fix:`
- `test:`
- `docs:`
- `refactor:`
- `chore:`

---

# 10. Integration checkpoints

| Deadline | Checkpoint | Required proof |
|---|---|---|
| 00:30 | Contract freeze | Shared models and interfaces agreed |
| 02:00 | Independent foundations | Each owner can run their module or tests with mocks |
| 04:00 | Core modules | Scheduling, RAG, MCP and handoff have standalone behavior |
| 05:30 | Tool boundaries | Voice orchestrator can call stable interfaces |
| 06:30 | Safety | Authorization, handoff persistence and failure cases tested |
| 07:30 | Integration readiness | Each module passes independent tests |
| 08:30 | Integrated build | Real adapters composed; no private cross-feature imports |
| 09:30 | Demo readiness | Each owner demonstrates their capability |
| 10:00 | Submission freeze | Tests, README, environment and demo checked |

At every checkpoint, each developer reports:

- **Done:** What works and how it was tested.
- **Not done:** What remains.
- **Blocker:** Exact dependency or failure.
- **Next action:** Concrete next step.

---

# 11. Definition of done by developer

### Shubham

- [ ] Backend foundation and contracts exist.
- [ ] Orchestrator depends on interfaces.
- [ ] Voice flow works with fake tools.
- [ ] Existing LiveKit behavior is preserved.
- [ ] Architecture tests prevent private cross-feature imports.
- [ ] Integrated application handles tool failures safely.

### Kushal

- [ ] Scheduling service works independently.
- [ ] Calendar provider is behind an adapter.
- [ ] Availability and booking tests pass.
- [ ] Duplicate/overlap protection is tested.
- [ ] Appointment authorization is enforced.
- [ ] Calendar failure is handled safely.

### Sumit

- [ ] Approved KB source exists.
- [ ] Retrieval service works independently.
- [ ] Evidence and source identifiers are returned.
- [ ] Unsupported queries return no-evidence.
- [ ] Grounding evaluation tests pass.
- [ ] RAG does not depend on scheduling or MCP.

### Yash

- [ ] MCP server runs independently.
- [ ] MCP tools return validated structured data.
- [ ] LiveKit `MCPToolset` integration is verified.
- [ ] Handoff service persists tickets independently.
- [ ] Handoff failure is reported honestly.
- [ ] MCP and handoff do not depend on each other.

---

# 12. Final acceptance criteria

The team is ready to demonstrate the integrated system only when:

1. Each module can run and be tested without the other feature implementations.
2. The voice orchestrator works with fake tools.
3. Scheduling can complete a booking without RAG or MCP.
4. RAG can retrieve evidence without scheduling or MCP.
5. MCP can run and serve tools without the voice agent.
6. Handoff can persist a ticket without RAG, MCP, or scheduling.
7. The integrated voice agent invokes the real implementations through public interfaces.
8. An unavailable optional module does not crash unrelated features.
9. No feature reaches into another feature's private database or internal functions.
10. Every capability claimed in the demo has been verified.

## Final team instruction

Build independently, integrate through contracts, and test continuously.

**Shubham owns the foundation and composition layer. Kushal owns scheduling. Sumit owns RAG. Yash owns MCP and human handoff.**

Do not make one developer wait for another developer's implementation. If a feature is unfinished, use its agreed mock and continue.

The objective is parallel progress with predictable integration—not four people editing the same files or building one tightly coupled application.
