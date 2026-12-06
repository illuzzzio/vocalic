# Vocalic

Vocalic is a Clerk-authenticated React dashboard and FastAPI service for building AssemblyAI-powered business voice agents.

## What it includes

- AssemblyAI library voices and consented-clone ID profiles, stored per user in Neon Postgres.
- Saved per-agent instructions plus a searchable knowledge base for documents, spreadsheets, images, and video-audio transcription.
- Speech-to-text, LLM answers, and text-to-speech through AssemblyAI.
- Live browser microphone conversations with interruption handling and spoken replies.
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

## Knowledge and browser voice

Set each agent's saved instructions in **Knowledge**. Uploads are limited to 10 MB per file; supported video formats are MP4, MOV, WebM, and M4V, and Vocalic sends the media to AssemblyAI to transcribe its audio track. Image OCR runs locally and requires Tesseract.

In **Agents**, select **Talk to agent** and allow microphone access. Use HTTPS in deployed environments (localhost is allowed for development). Speaking while a reply is playing interrupts it; the agent then processes the new utterance. Typing a question and pressing Enter also stops the current voice conversation and submits the new question. LLM text streams as it is generated, and complete phrases are sent to a single persistent AssemblyAI TTS WebSocket for incremental PCM playback. The dashboard reports first-token, first-audio, and total response latency for each turn.

## Phone routing

1. In Twilio Console, buy or select a voice-capable phone number. Add `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` to the backend `.env`; keep both values server-side.
2. Deploy FastAPI on a publicly reachable HTTPS host with WebSocket support, then set `PUBLIC_BASE_URL` to that exact HTTPS origin and restart the API.
3. In Vocalic, select an agent with a saved voice and open **Phone**. Enter the Twilio incoming phone number's `PN...` SID; Vocalic configures its voice webhook using the Twilio REST API. Alternatively, copy the webhook URL shown there and set it as the number's **A call comes in** webhook in Twilio Console using HTTP `POST`.
4. Call the Twilio number to test. To use it for an existing business line, configure conditional call forwarding (for busy/no-answer) with the business phone provider to the Twilio number.
5. In production, make sure the webhook URL and `PUBLIC_BASE_URL` match exactly. Twilio must be able to reach both the HTTPS webhook and WSS media stream.

Twilio webhook signature validation is mandatory in production. Use a valid `PUBLIC_BASE_URL` that exactly matches the configured Twilio URL.

## Security notes

- Never expose `ASSEMBLYAI_API_KEY`, `TWILIO_AUTH_TOKEN`, `DATABASE_URL`, or Clerk’s secret key to Vite/React.
- `AUTH_BYPASS_ENABLED` is local-development-only; production always requires Clerk session verification.
- `.env` is now ignored for future changes. If your existing `.env` was ever committed, rotate the AssemblyAI key and remove it from git tracking/history before pushing.
