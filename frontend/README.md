# Web UI

Next.js 15 voice console for Ava, based on LiveKit's [agent-starter-react](https://github.com/livekit-examples/agent-starter-react) (MIT, see `LICENSE`).

## Features

- **Live Voice Call (`/app`):** Card-based call interface with real-time 28-bar audio visualizer, live caller/assistant captions, mute/unmute, microphone selector, and inline cards for offered slots, latest booking, and handoff status.
- **Live Conversation:** RAG-grounded Q&A over saved voice calls, upcoming bookings, and the clinic knowledge base, plus a recent calls strip.
- **Calendar & Bookings:** Monthly/daily schedule view with provider filtering (`Dr. Anil Sharma`, `Priya Rao`) and full create/reschedule/cancel support synced with SQLite and Google Calendar.

## API Routes

- `POST /api/token` — Rate-limited LiveKit room token issuer with explicit `scheduler` agent dispatch.
- `GET/POST/PATCH/DELETE /api/bookings` — SQLite + Google Calendar booking CRUD with `BEGIN IMMEDIATE` overlap protection.
- `GET/POST /api/chat` — Saved call transcripts/summaries and grounded RAG chat.
- `GET /api/handoffs` — Human handoff queue and `HUMAN_AGENT_ONLINE` status.

Configured with `output: 'standalone'` and `outputFileTracingRoot` in `next.config.ts` for Docker and AWS ECS deployment.

See the [root README](../README.md) for setup.
