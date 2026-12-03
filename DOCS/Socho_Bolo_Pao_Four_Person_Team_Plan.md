# Socho Bolo Pao — Four-Person Backend and Feature Ownership Plan

**Project:** Socho Bolo Pao — AI Voice Agent for Appointment Scheduling  
**Repository:** https://github.com/frag2win/Socho-bolo-paao  
**Team:** Yash (Dev 1 — Lead), Shubham (Dev 2), Kushal (Dev 3), Sumit (Dev 4 — Beginner)  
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
- RAG and MCP must work without scheduling, handoff, or the voice interface.
- Handoff, KB content, and cost logging must work without WebRTC, async audio streaming, or scheduling internals.
- Voice orchestration must work against fake implementations (`FakeSchedulingService`, `FakeKnowledgeService`, `FakeHandoffService`) of all feature interfaces until integration.

The final application composes these modules through the voice orchestrator. This is a modular monolith, not a microservices project.

---

## 2. Team ownership at a glance

| Developer | Role & Branch | Owned Modules & Responsibilities | Must not depend on |
|---|---|---|---|
| **Yash (Dev 1 — Lead)** | Voice Pipeline & Orchestrator (`feat/voice-orchestrator`) | • Configure LiveKit `AgentSession` with the ₹0 stack (Deepgram Nova-3 multi STT + Groq/Gemini Flash LLM + Deepgram Aura TTS).<br>• Manage conversation state, mid-turn corrections, and English/Hindi switching.<br>• Build orchestrator tool routing, confirmation prompts, and attach `MCPToolset` at the composition boundary.<br>• Own backend foundation, shared contracts, DI, and Gate C integration. | Internal implementation of scheduling, RAG, MCP, or handoff |
| **Shubham (Dev 2)** | Scheduling & Backend Security (`feat/scheduling`) | • Implement `SchedulingService` (`check_availability`, `create_booking`, plus `reschedule` and `cancel`) in `app/features/scheduling/` backed by SQLite.<br>• Enforce `ActorContext.is_verified` checks before reading/modifying bookings.<br>• Prevent double-bookings via SQLite `BEGIN IMMEDIATE` transactions, slot uniqueness constraints, and `idempotency_key` checks. | Voice agent, RAG, MCP, handoff |
| **Kushal (Dev 3)** | Knowledge Base (RAG) & MCP Server (`feat/knowledge-mcp`) | • Implement `KnowledgeService.search()` in `app/features/knowledge/` with strict evidence/source returns and an `"I don't have that information"` fallback.<br>• Build the standalone MCP server (`app/features/mcp/`) exposing read-only tools: `get_business_hours`, `get_service_information`, and `get_provider_information`. | Scheduling, handoff, voice internals |
| **Sumit (Dev 4 — Beginner)** | Handoff, KB Content, Cost Logger & QA (`feat/handoff-ops`) | • 3 beginner-friendly Python tasks using basic Pydantic, file I/O, SQLite, and pytest—no WebRTC or async audio streaming required:<br>1. Handoff service & persistence<br>2. KB content authoring & validation<br>3. Cost logger & integration/QA tests against frozen contracts | Scheduling internals, voice internals, WebRTC/async audio |

### Ownership boundaries

- **Yash (Dev 1 — Lead)** owns the **composition layer**, shared contracts, LiveKit `AgentSession` (₹0 stack), conversation state, and tool routing — not the business logic of every feature.
- **Shubham (Dev 2)** owns all scheduling rules, SQLite persistence, `ActorContext.is_verified` security checks, and double-booking prevention.
- **Kushal (Dev 3)** owns knowledge ingestion/retrieval (`KnowledgeService.search()`), evidence results, and the standalone read-only MCP server.
- **Sumit (Dev 4 — Beginner)** owns human-handoff workflows, KB content files, cost logging, and contract/integration QA tests.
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
             Yash (Dev 1): Voice Orchestrator
                (feat/voice-orchestrator)
                           |
                  Shared public contracts
                           |
       +-------------------+-------------------+
       |                   |                   |
       v                   v                   v
  Scheduling        Knowledge & MCP      Handoff & Ops
Shubham (Dev 2)     Kushal (Dev 3)      Sumit (Dev 4)
(feat/scheduling)  (feat/knowledge-mcp) (feat/handoff-ops)
       |                   |                   |
       v                   v                   v
 SQLite + Security   KB + MCP Server    Handoff / Cost / QA

       Shared foundation — Yash (Dev 1):
       contracts, config, DI, errors, logging,
       lifecycle, test fixtures, architecture checks
```

The diagram shows ownership and composition, not direct dependencies between feature implementations.

**Only the orchestrator should compose the feature modules.** Feature modules must not import one another's private code or directly access one another's databases.

---

## 4. Individual responsibility documents

### Developer 1 (Lead) — Yash (`feat/voice-orchestrator`)

#### Main objective
Create the backend foundation, shared contracts, and LiveKit voice orchestration layer so the other three developers can implement their modules independently.

#### Responsibilities
- **LiveKit `AgentSession` (₹0 stack):** Configure Deepgram Nova-3 multi STT + Groq/Gemini Flash LLM + Deepgram Aura TTS.
- **Conversation & Language State:** Manage conversation state, mid-turn corrections, and English/Hindi switching.
- **Orchestrator & Composition:** Build orchestrator tool routing, confirmation prompts, and attach `MCPToolset` at the composition boundary.
- **Fake-first Development & Gate C Integration:** Build the full voice flow against `FakeSchedulingService`, `FakeKnowledgeService`, and `FakeHandoffService`, then replace those fakes with Shubham (Dev 2), Kushal (Dev 3), and Sumit (Dev 4)'s real classes at **Gate C (Hour 7:30)**.

---

### Developer 2 — Shubham (`feat/scheduling`)

#### Main objective
Build a safe, verified, and double-booking-proof scheduling module backed by SQLite.

#### Responsibilities
- **SchedulingService (`app/features/scheduling/`):** Implement `check_availability`, `create_booking`, `reschedule`, and `cancel` backed by SQLite.
- **Authorization:** Enforce `ActorContext.is_verified` checks before reading or modifying bookings.
- **Concurrency & Idempotency:** Prevent double-bookings via SQLite `BEGIN IMMEDIATE` transactions, slot uniqueness constraints, and `idempotency_key` checks.
- **Testing:** Unit and concurrency tests for booking, rescheduling, cancellation, and verification failures.

---

### Developer 3 — Kushal (`feat/knowledge-mcp`)

#### Main objective
Build the grounded RAG knowledge service and the standalone read-only MCP server.

#### Responsibilities
- **KnowledgeService (`app/features/knowledge/`):** Implement `KnowledgeService.search()` with strict evidence/source returns and an `"I don't have that information"` fallback when no grounded answer is found.
- **Standalone MCP Server (`app/features/mcp/`):** Expose read-only tools:
  - `get_business_hours`
  - `get_service_information`
  - `get_provider_information`
- **Testing:** Retrieval accuracy, fallback behavior, and MCP tool schema/response tests.

---

### Developer 4 (Beginner) — Sumit (`feat/handoff-ops`)

#### Main objective
Deliver 3 beginner-friendly Python tasks using basic Pydantic, file I/O, SQLite, and pytest—with **0 dependencies** on WebRTC or async audio streaming.

#### Responsibilities
1. **Task 1 — Handoff Service:** Implement human-handoff models and SQLite persistence using Pydantic and basic SQLite (0 dependencies on other modules).
2. **Task 2 — KB Content & Cost Logger:** Author/validate structured KB content files (file I/O) and implement a simple cost logger (0 dependencies on other modules).
3. **Task 3 — Integration & QA Tests:** Write the integration test file against the frozen contracts right away, and run it against Shubham (Dev 2) and Kushal (Dev 3)'s merged branches at **Gate C (Hour 7:30)**.
