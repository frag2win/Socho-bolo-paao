# Socho Bolo Pao — AI Voice Agent for Appointment Scheduling

**Deployed Link:** https://bracelets-amendments-mandatory-rob.trycloudflare.com/app

A real-time bilingual (English & Hindi) voice agent that books, reschedules, and cancels appointments in SQLite + Google Calendar, answers grounded business questions via RAG/MCP, and escalates to human staff via SQLite handoff tickets.

Built on [LiveKit Agents](https://docs.livekit.io/agents) for real-time audio and a modular monolith Python backend.

## Demo Video

- [Watch the Demo Video (`demo_video/final_submission.mp4`)](demo_video/final_submission.mp4)

## What it does

- **Understands natural speech & English/Hindi switching:** Uses Deepgram Nova-3 (`multi`) STT and conversation state tracking (`ConversationState`) to switch smoothly between English and Hindi.
- **Manages multi-turn conversations & corrections:** Asks one question at a time, honors spelled-out names, invalidates stale confirmations on mid-turn corrections, and confirms once before booking, rescheduling, or cancelling.
- **Full scheduling lifecycle with concurrency protection:** Checks real availability per provider (`Dr. Anil Sharma`, `Priya Rao`) across SQLite + Google Calendar, prevents double-bookings via `BEGIN IMMEDIATE` transactions and `idempotency_key`, normalizes caller IDs, and enforces `RequestContext.is_verified` before listing, rescheduling, or cancelling bookings.
- **Grounded Knowledge Base (RAG) & Read-Only MCP:** Answers business, service, and provider questions strictly from the validated JSON knowledge catalog with an `"I don't have that information."` fallback, and exposes `get_business_hours`, `get_service_information`, and `get_provider_information` via MCP.
- **Human Handoff Persistence:** Escalates unresolved requests into a SQLite `handoff_requests` queue.
- **Post-call summaries:** Summarizes each call at shutdown and attaches it to booked events.

A typical call:

> **Ava:** Hi, this is Ava. How can I help?\
> **Caller:** I need a dental checkup tomorrow at 10.\
> **Ava:** 10 AM tomorrow is taken. I have 9 AM, 9:30, or 10:30. Would any of those work?\
> **Caller:** 10:30 works. I'm Sam.\
> **Ava:** Would you like a calendar invite by email?\
> **Caller:** No thanks.\
> **Ava:** So that's a dental checkup for Sam on Friday, October 23rd at 10:30 AM. Shall I book it?\
> **Caller:** Yes.\
> **Ava:** You're all set. Anything else? … Have a great day!

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>Next.js UI] -- WebRTC audio --> LK[LiveKit Cloud<br/>room]
    U -- POST /api/token --> T[Token route<br/>rate limited]
    T -- JWT + agent dispatch --> U
    LK <--> A[Ava agent worker<br/>LiveKit Agents, Python]
    A -- STT / LLM / TTS --> INF[LiveKit Inference]
    A -- list / insert events --> G[Google Calendar API]
```

| Stage | Default Choice (₹0 Stack) | Why |
|---|---|---|
| Speech to text | Deepgram Nova-3 (`multi`) | Streaming multilingual STT supporting English & Hindi switching |
| Turn detection | LiveKit turn detector + VAD | Knows when the caller has finished, even mid-sentence pauses; supports barge-in |
| LLM | Groq Llama 3.3 70B (`groq/llama-3.3-70b-versatile`) | Fast multi-turn tool calling (swappable to Gemini Flash via `LLM_MODEL`) |
| Text to speech | Cartesia Sonic 3 (`cartesia/sonic-3`) | Low-latency streaming multilingual TTS (English & Hindi; swappable via `TTS_MODEL`) |
| Calendar & Persistence | SQLite + Google Calendar API v3 (OAuth) | Atomic double-booking protection + real Google Calendar sync |

All models go through LiveKit Inference, so one LiveKit API key covers the whole voice pipeline. Each model can be swapped with an environment variable (see [Configuration](#configuration)).

### Measured latency

From a console session, user stops speaking → agent starts speaking:

| End of turn | LLM first token | TTS first audio | Total |
|---|---|---|---|
| 453 ms | 550 ms | 159 ms | **~1.5 s** |

TTS first audio for the same sentence, measured from the agent:

| Model | First audio |
|---|---|
| Cartesia Sonic 3 | 0.58 s |
| Deepgram Aura 2 | 1.16 s |
| Fish Audio S2.1 Pro (free tier) | 1.5–1.7 s |

Cartesia is the default. Fish Audio's free model costs nothing and is used for development testing.

## Design decisions

- **The agent never books without an explicit yes.** The prompt requires a single read-back before booking. As a second check, `book_appointment` re-validates availability, business hours and the past-time rule in code, because it can't rely on the LLM alone.
- **Tools return plain sentences, not errors.** Results like "That time is already booked. Nearest open times: …" can be spoken directly, so failures turn into a natural reply instead of a dead end.
- **Date math lives in the LLM; date validation lives in code.** The LLM turns "next Friday" into an ISO date using the date in its prompt. The tools parse, validate and reject anything malformed.
- **Calendar calls run off the event loop** (`asyncio.to_thread`), so a slow Google API response never stalls the audio pipeline.
- **The public demo is protected.** The token route limits requests per visitor and per day, and calls end after 5 minutes. Every call costs inference credits, so an open link can't drain them.

## Project layout

```
agent/
  app/
    main.py            Composition root & LiveKit AgentServer entrypoint
    contracts/         Shared Pydantic v2 models & feature Protocol interfaces
    core/              Config, structured logging, error codes, lifecycle
    dependencies/      ServiceContainer & prod/test provider factories
    features/          scheduling/, knowledge/, handoff/, mcp/ (isolated modules)
    voice/             Scheduler, VoiceOrchestrator, ConversationState, session lifecycle
    infrastructure/    SQLite migrations, Google Calendar client, KB loader/catalog
  tests/               unit/, contracts/, architecture/, integration/
  calendar_client.py   Google Calendar OAuth helper & facade
  Dockerfile           image for LiveKit Cloud
frontend/              Next.js voice console (Live Voice Call, Live Conversation RAG, Calendar & Bookings)
  app/api/token/       issues LiveKit tokens, dispatches the agent, rate limits
  app/api/bookings/    SQLite + Google Calendar CRUD with overlap & conflict checks
  app/api/chat/        RAG chat & saved voice call history/summaries
  app/api/handoffs/    human handoff queue & online/offline status
```

## Running locally

**Requirements:** Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22+, a free [LiveKit Cloud](https://cloud.livekit.io) project, and a Google Cloud project.

### 1. Google Calendar access (one time)

1. Create a Google Cloud project and enable the **Google Calendar API**.
2. Set up the OAuth consent screen (External) and add your Google account as a test user.
3. Create an OAuth client of type **Desktop app** and save the JSON as `agent/credentials.json`.

### 2. Agent

```bash
cd agent
cp .env.example .env.local        # fill in LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET
uv sync --dev
uv run python calendar_client.py  # opens a browser to sign in; saves token.json
uv run python -m app.main console # talk to Ava in the terminal
uv run python -m app.main dev     # or: serve the web UI
```

### 3. Web UI

```bash
cd frontend
cp .env.example .env.local        # same LiveKit values, plus AGENT_NAME=scheduler
pnpm install
pnpm dev                          # http://localhost:3000
```

## Tests

```bash
cd agent
uv run pytest
```

- `test_slots.py` covers free-slot search, business hours and weekends. Runs offline.
- `test_conversation.py` runs Ava in text mode against the real LLM, with a fake calendar. It checks that she:
  - books only after the caller confirms, with the correct date and time,
  - offers alternatives when a slot is taken,
  - refuses times outside business hours.

  The checks combine assertions on the tool calls with an LLM judge on the replies. These tests need LiveKit credentials and are skipped without them. Like any LLM test, they can occasionally fail. In my runs they passed 9 out of 10 times.

## Deployment

- **Agent:** LiveKit Cloud (`lk agent create`, config in `agent/livekit.toml`). The Google token is passed in as the `GOOGLE_TOKEN_JSON` secret and is never baked into the image.
- **Web UI:** Next.js standalone build behind a Cloudflare Tunnel.

## Configuration

Agent environment variables (all optional except LiveKit credentials):

| Variable | Default | Purpose |
|---|---|---|
| `TIMEZONE` | `America/New_York` | Calendar time zone |
| `CALENDAR_ID` | `primary` | Which calendar to book into |
| `STT_MODEL` / `LLM_MODEL` / `TTS_MODEL` / `TTS_VOICE` | see `agent.py` | Swap models without code changes |
| `MAX_CALL_SECONDS` | `300` | Call time limit |

Web UI: `CALLS_PER_IP_PER_HOUR` (default 10) and `CALLS_PER_DAY` (default 40).

## Assumptions and limitations

- **One calendar.** Ava acts as the receptionist for a single calendar, such as a business or a provider. Callers are invited by email instead of having their own calendars modified.
- **Fixed business hours and 30-minute slots.** Both are constants in `calendar_client.py`.
- **No cancellation or rescheduling yet.** These would be the next tools to add, using the same pattern.
- **Unverified OAuth app.** The app is published (in production) but not verified by Google, so signing in shows an "unverified app" warning. Refresh tokens no longer expire after 7 days as they did in testing mode. `agent/scripts/refresh_google_token.sh` signs in again and updates the deployed agent in one step if the token is ever revoked. If the token does lapse, Ava tells callers the calendar is unavailable instead of failing mid-call.
