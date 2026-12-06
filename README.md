# Vocalic

Vocalic is a Clerk-authenticated React dashboard and FastAPI service for building AssemblyAI-powered business voice agents.

## What it includes

- AssemblyAI library voices and consented-clone ID profiles, stored per user in Neon Postgres.
- Agent instructions plus a searchable knowledge base for PDF, DOCX, CSV/Excel, text, and OCR-readable images.
- Speech-to-text, LLM answers, and text-to-speech through AssemblyAI.
- A secure Twilio webhook and bidirectional Media Streams bridge for phone calls.
- A green/black Vite React dashboard with Clerk sign-in.

## Required accounts and configuration

Copy [`.env.example`](.env.example) to `.env` and set:

| Service | Variables | Why it is needed |
| --- | --- | --- |
| AssemblyAI | `ASSEMBLYAI_API_KEY` | STT, LLM Gateway, and TTS. One key covers all three. |
| Neon Postgres | `DATABASE_URL` | Agent, voice-ID, knowledge, and call-session storage. Use its pooled URL at runtime. |
| Clerk | `CLERK_JWKS_URL`, `CLERK_ISSUER`, `CLERK_AUTHORIZED_PARTIES` | Verify dashboard session tokens in FastAPI. |
| Public HTTPS host | `PUBLIC_BASE_URL` | Required before Twilio can reach the service. |

For the React app, copy [`frontend/.env.example`](frontend/.env.example) to `frontend/.env` and set `VITE_CLERK_PUBLISHABLE_KEY` plus `VITE_API_BASE_URL`.

Optional integration:

| Service | Variables / setup | When needed |
| --- | --- | --- |
| Twilio Programmable Voice | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | Connect a Twilio number from the dashboard and validate voice webhooks. You also need a voice-enabled Twilio number. |
| Tesseract OCR | install the system binary; optional `TESSERACT_CMD` | Extract knowledge from screenshot/image uploads. No API key is required. |

AssemblyAI currently creates a cloned voice in its dashboard after consent is confirmed. Paste the resulting voice ID into Vocalic; it is stored in Neon and used by both browser and phone TTS. Do not collect or clone a voice without the speaker's permission.

## Run locally

```powershell
uv sync
uv run uvicorn backend.app.main:app --reload --port 8000
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

On first local API startup, tables are created when `AUTO_CREATE_SCHEMA=true`. For production, apply [`backend/migrations/001_initial.sql`](backend/migrations/001_initial.sql) using the direct, non-pooler Neon URL and set `AUTO_CREATE_SCHEMA=false`.

## Phone routing

1. Give each agent a selected AssemblyAI voice and activate the agent.
2. In **Phone**, copy the generated webhook URL into a Twilio voice-enabled number, or enter its `PN...` incoming-phone-number SID to configure a number on the configured Twilio account.
3. In the business phone provider/PBX, enable conditional call forwarding (forward on no answer/busy) to that Twilio number.
4. Deploy the API on public HTTPS/WSS before testing a real call. Twilio calls the webhook, streams 8 kHz mu-law audio to the FastAPI bridge, and receives AssemblyAI’s spoken response back.

Twilio webhook signature validation is mandatory in production. Use a valid `PUBLIC_BASE_URL` that exactly matches the configured Twilio URL.

## Security notes

- Never expose `ASSEMBLYAI_API_KEY`, `TWILIO_AUTH_TOKEN`, `DATABASE_URL`, or Clerk’s secret key to Vite/React.
- `AUTH_BYPASS_ENABLED` is local-development-only; production always requires Clerk session verification.
- `.env` is now ignored for future changes. If your existing `.env` was ever committed, rotate the AssemblyAI key and remove it from git tracking/history before pushing.
