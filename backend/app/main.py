from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import json
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile, WebSocket, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from twilio.request_validator import RequestValidator
from twilio.rest import Client as TwilioClient
from twilio.twiml.voice_response import Connect, VoiceResponse

from .auth import CurrentUser, require_user
from .config import settings
from .database import SessionLocal, create_schema_if_enabled, dispose_engine, get_db
from .models import Agent, CallSession, KnowledgeChunk, KnowledgeDocument, VoiceProfile
from .schemas import (
    AgentCreate,
    AgentRead,
    AgentReply,
    AgentUpdate,
    ChatTurn,
    KnowledgeDocumentRead,
    PhoneNumberConfig,
    VoiceProfileCreate,
    VoiceProfileRead,
)
from .services.agent import answer_agent, prepare_agent_messages
from .services.assembly import (
    create_browser_tts_session,
    stream_agent_response,
    synthesize_browser_audio,
    transcribe_audio,
)
from .services.knowledge import chunk_text, extract_media_text
from .services.twilio_media import run_twilio_media_stream


ASSEMBLYAI_LIBRARY_VOICES = [
    {"id": "aai-kyla", "name": "Kyla", "language": "english", "accent": "American"},
    {"id": "aai-jane", "name": "Jane", "language": "english", "accent": "American"},
    {"id": "aai-michael", "name": "Michael", "language": "english", "accent": "American"},
    {"id": "aai-anna", "name": "Anna", "language": "english", "accent": "American"},
    {"id": "aai-constanza", "name": "Constanza", "language": "spanish", "accent": "Mexican Spanish"},
]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    app.state.database_ready = await create_schema_if_enabled()
    yield
    await dispose_engine()


app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "X-Dev-User-Id"],
)


def _public_base_url() -> str:
    if not settings.public_base_url:
        raise HTTPException(status_code=503, detail="PUBLIC_BASE_URL is required for Twilio phone connections.")
    return settings.public_base_url.rstrip("/")


def _twilio_voice_url(agent_id: UUID) -> str:
    return f"{_public_base_url()}/webhooks/twilio/voice/{agent_id}"


def _twilio_status_url(agent_id: UUID) -> str:
    return f"{_public_base_url()}/webhooks/twilio/status/{agent_id}"


def _twilio_media_url(agent_id: UUID) -> str:
    base = _public_base_url()
    if base.startswith("https://"):
        base = "wss://" + base.removeprefix("https://")
    elif base.startswith("http://"):
        base = "ws://" + base.removeprefix("http://")
    return f"{base}/webhooks/twilio/media/{agent_id}"


async def _owned_agent(session: AsyncSession, user: CurrentUser, agent_id: UUID) -> Agent:
    agent = await session.scalar(select(Agent).where(Agent.id == agent_id, Agent.owner_id == user.id))
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    return agent


async def _validate_twilio_request(request: Request, form: dict[str, str]) -> None:
    if not settings.twilio_token:
        if settings.environment == "production":
            raise HTTPException(status_code=503, detail="TWILIO_AUTH_TOKEN is required in production.")
        return
    base = _public_base_url() if settings.public_base_url else str(request.base_url).rstrip("/")
    signed_url = f"{base}{request.url.path}"
    if request.url.query:
        signed_url += f"?{request.url.query}"
    signature = request.headers.get("X-Twilio-Signature", "")
    if not RequestValidator(settings.twilio_token).validate(signed_url, form, signature):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature.")


@app.get("/health")
async def health() -> dict[str, bool]:
    return {
        "ok": True,
        "database_configured": SessionLocal is not None,
        "database_ready": bool(getattr(app.state, "database_ready", False)),
        "assemblyai_configured": bool(settings.assembly_key),
    }


@app.get(f"{settings.api_prefix}/voices/library")
async def voice_library(_: CurrentUser = Depends(require_user)) -> list[dict[str, str]]:
    return ASSEMBLYAI_LIBRARY_VOICES


@app.get(f"{settings.api_prefix}/voices", response_model=list[VoiceProfileRead])
async def list_voices(
    user: CurrentUser = Depends(require_user), session: AsyncSession = Depends(get_db)
) -> list[VoiceProfile]:
    return list((await session.scalars(select(VoiceProfile).where(VoiceProfile.owner_id == user.id).order_by(VoiceProfile.created_at.desc()))).all())


@app.post(f"{settings.api_prefix}/voices", response_model=VoiceProfileRead, status_code=status.HTTP_201_CREATED)
async def create_voice(
    payload: VoiceProfileCreate,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> VoiceProfile:
    if payload.mode == "clone" and not payload.consent_attested:
        raise HTTPException(status_code=422, detail="You must confirm the speaker consented to voice cloning.")
    if payload.mode == "library" and payload.provider_voice_id not in {voice["id"] for voice in ASSEMBLYAI_LIBRARY_VOICES}:
        raise HTTPException(status_code=422, detail="Choose a supported AssemblyAI library voice.")
    existing = await session.scalar(
        select(VoiceProfile).where(
            VoiceProfile.owner_id == user.id, VoiceProfile.provider_voice_id == payload.provider_voice_id
        )
    )
    if existing:
        return existing
    voice = VoiceProfile(owner_id=user.id, provider="assemblyai", **payload.model_dump())
    session.add(voice)
    await session.commit()
    await session.refresh(voice)
    return voice


@app.delete(f"{settings.api_prefix}/voices/{{voice_id}}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_voice(
    voice_id: UUID, user: CurrentUser = Depends(require_user), session: AsyncSession = Depends(get_db)
) -> Response:
    voice = await session.scalar(select(VoiceProfile).where(VoiceProfile.id == voice_id, VoiceProfile.owner_id == user.id))
    if voice is None:
        raise HTTPException(status_code=404, detail="Voice profile not found.")
    if await session.scalar(select(Agent).where(Agent.voice_profile_id == voice.id).limit(1)):
        raise HTTPException(status_code=409, detail="This voice is used by an agent. Choose another voice before deleting it.")
    await session.delete(voice)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get(f"{settings.api_prefix}/agents", response_model=list[AgentRead])
async def list_agents(
    user: CurrentUser = Depends(require_user), session: AsyncSession = Depends(get_db)
) -> list[Agent]:
    return list((await session.scalars(select(Agent).where(Agent.owner_id == user.id).order_by(Agent.created_at.desc()))).all())


@app.post(f"{settings.api_prefix}/agents", response_model=AgentRead, status_code=status.HTTP_201_CREATED)
async def create_agent(
    payload: AgentCreate,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> Agent:
    voice = await session.scalar(select(VoiceProfile).where(VoiceProfile.id == payload.voice_profile_id, VoiceProfile.owner_id == user.id))
    if voice is None:
        raise HTTPException(status_code=422, detail="Select one of your saved voice profiles.")
    agent = Agent(owner_id=user.id, **payload.model_dump())
    session.add(agent)
    await session.commit()
    await session.refresh(agent, attribute_names=["voice_profile"])
    return agent


@app.patch(f"{settings.api_prefix}/agents/{{agent_id}}", response_model=AgentRead)
async def update_agent(
    agent_id: UUID,
    payload: AgentUpdate,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> Agent:
    agent = await _owned_agent(session, user, agent_id)
    changes = payload.model_dump(exclude_unset=True)
    if "voice_profile_id" in changes:
        voice = await session.scalar(
            select(VoiceProfile).where(VoiceProfile.id == changes["voice_profile_id"], VoiceProfile.owner_id == user.id)
        )
        if voice is None:
            raise HTTPException(status_code=422, detail="Select one of your saved voice profiles.")
    for field, value in changes.items():
        setattr(agent, field, value)
    await session.commit()
    await session.refresh(agent, attribute_names=["voice_profile"])
    return agent


@app.delete(f"{settings.api_prefix}/agents/{{agent_id}}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(
    agent_id: UUID, user: CurrentUser = Depends(require_user), session: AsyncSession = Depends(get_db)
) -> Response:
    agent = await _owned_agent(session, user, agent_id)
    await session.delete(agent)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get(f"{settings.api_prefix}/agents/{{agent_id}}/knowledge", response_model=list[KnowledgeDocumentRead])
async def list_knowledge(
    agent_id: UUID, user: CurrentUser = Depends(require_user), session: AsyncSession = Depends(get_db)
) -> list[KnowledgeDocument]:
    await _owned_agent(session, user, agent_id)
    return list(
        (await session.scalars(select(KnowledgeDocument).where(KnowledgeDocument.agent_id == agent_id).order_by(KnowledgeDocument.created_at.desc()))).all()
    )


@app.delete(
    f"{settings.api_prefix}/agents/{{agent_id}}/knowledge/{{document_id}}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_knowledge_document(
    agent_id: UUID,
    document_id: UUID,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    await _owned_agent(session, user, agent_id)
    document = await session.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.agent_id == agent_id,
            KnowledgeDocument.owner_id == user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found.")
    await session.delete(document)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post(f"{settings.api_prefix}/knowledge/upload", response_model=KnowledgeDocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_knowledge(
    agent_id: UUID = Form(...),
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> KnowledgeDocument:
    await _owned_agent(session, user, agent_id)
    filename = (file.filename or "untitled").replace("/", "_").replace("\\", "_")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(content) > settings.max_knowledge_file_bytes:
        raise HTTPException(status_code=413, detail="The file is larger than the 10 MB knowledge-base limit.")
    extracted_text, extraction_method = await extract_media_text(filename, content)
    chunks = chunk_text(extracted_text)
    if not chunks:
        raise HTTPException(status_code=422, detail="No readable text was found in this file.")
    document = KnowledgeDocument(
        owner_id=user.id,
        agent_id=agent_id,
        filename=filename,
        mime_type=file.content_type,
        size_bytes=len(content),
        extraction_method=extraction_method,
        extracted_text=extracted_text,
        status="ready",
    )
    document.chunks = [KnowledgeChunk(ordinal=index, content=chunk) for index, chunk in enumerate(chunks)]
    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document


@app.post(f"{settings.api_prefix}/agents/{{agent_id}}/reply", response_model=AgentReply)
async def reply_to_agent(
    agent_id: UUID,
    payload: ChatTurn,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> AgentReply:
    agent = await _owned_agent(session, user, agent_id)
    reply, sources = await answer_agent(session, agent, payload.message, payload.history)
    return AgentReply(reply=reply, sources=sources)


def _sse_event(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.post(f"{settings.api_prefix}/agents/{{agent_id}}/conversation-stream")
async def stream_agent_conversation(
    agent_id: UUID,
    payload: ChatTurn,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    agent = await _owned_agent(session, user, agent_id)
    messages, sources = await prepare_agent_messages(session, agent, payload.message, payload.history)
    tts_session = create_browser_tts_session(
        agent.voice_profile.provider_voice_id,
        agent.voice_profile.language,
    )

    async def events() -> AsyncIterator[str]:
        async for event, data in stream_agent_response(messages, tts_session):
            if event == "meta":
                data["sources"] = sources
            yield _sse_event(event, data)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@app.post(f"{settings.api_prefix}/agents/{{agent_id}}/speak")
async def speak_agent_reply(
    agent_id: UUID,
    payload: ChatTurn,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    agent = await _owned_agent(session, user, agent_id)
    audio = await synthesize_browser_audio(payload.message, agent.voice_profile.provider_voice_id, agent.voice_profile.language)
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.post(f"{settings.api_prefix}/agents/{{agent_id}}/transcribe")
async def transcribe_agent_audio(
    agent_id: UUID,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await _owned_agent(session, user, agent_id)
    audio = await file.read()
    if not audio:
        raise HTTPException(status_code=422, detail="The audio file is empty.")
    return {"text": await transcribe_audio(audio)}


@app.post(f"{settings.api_prefix}/agents/{{agent_id}}/realtime-token")
async def create_realtime_token(
    agent_id: UUID,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> JSONResponse:
    await _owned_agent(session, user, agent_id)
    api_key = settings.assembly_key
    if not api_key:
        raise HTTPException(status_code=503, detail="ASSEMBLYAI_API_KEY is not configured.")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                "https://token.assemblyai.com/v1/token",
                headers={"Authorization": api_key},
                json={
                    "product": "streaming",
                    "expires_in_seconds": 60,
                    "max_session_duration_seconds": 900,
                    "access": {
                        "tts": {"enabled": False},
                        "speech_to_speech": {"enabled": False},
                        "llm_gateway": {"enabled": False},
                    },
                },
            )
            response.raise_for_status()
            body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="AssemblyAI could not issue a realtime token.") from exc

    token = body.get("token") if isinstance(body, dict) else None
    if not isinstance(token, str) or not token:
        raise HTTPException(status_code=502, detail="AssemblyAI returned an invalid realtime token response.")
    return JSONResponse({"token": token}, headers={"Cache-Control": "no-store"})


@app.get(f"{settings.api_prefix}/agents/{{agent_id}}/phone-connection")
async def phone_connection(
    agent_id: UUID, user: CurrentUser = Depends(require_user), session: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    await _owned_agent(session, user, agent_id)
    return {
        "voice_webhook_url": _twilio_voice_url(agent_id),
        "status_webhook_url": _twilio_status_url(agent_id),
        "instructions": "Configure this URL on a Twilio voice number, then set your business phone/PBX to conditionally forward unanswered calls to that number.",
    }


@app.put(f"{settings.api_prefix}/agents/{{agent_id}}/phone-connection")
async def configure_phone_connection(
    agent_id: UUID,
    payload: PhoneNumberConfig,
    user: CurrentUser = Depends(require_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await _owned_agent(session, user, agent_id)
    if not settings.twilio_account_sid or not settings.twilio_token:
        raise HTTPException(status_code=409, detail="Add TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN to configure a number from Vocalic.")

    def _configure() -> None:
        TwilioClient(settings.twilio_account_sid, settings.twilio_token).incoming_phone_numbers(payload.phone_number_sid).update(
            voice_url=_twilio_voice_url(agent_id),
            voice_method="POST",
            status_callback=_twilio_status_url(agent_id),
            status_callback_method="POST",
        )

    await asyncio.to_thread(_configure)
    return {"message": "Twilio number connected to this agent.", "voice_webhook_url": _twilio_voice_url(agent_id)}


@app.post("/webhooks/twilio/voice/{agent_id}")
async def twilio_voice_webhook(agent_id: UUID, request: Request, session: AsyncSession = Depends(get_db)) -> Response:
    form = {key: value for key, value in (await request.form()).items()}
    await _validate_twilio_request(request, form)
    agent = await session.scalar(select(Agent).where(Agent.id == agent_id, Agent.is_active.is_(True)))
    if agent is None:
        raise HTTPException(status_code=404, detail="This agent is unavailable.")
    call_sid = form.get("CallSid")
    if call_sid:
        existing = await session.scalar(select(CallSession).where(CallSession.twilio_call_sid == call_sid))
        if existing is None:
            session.add(
                CallSession(
                    agent_id=agent.id,
                    twilio_call_sid=call_sid,
                    from_number=form.get("From"),
                    to_number=form.get("To"),
                    status="in-progress",
                )
            )
            await session.commit()
    response = VoiceResponse()
    connect = Connect()
    connect.stream(url=_twilio_media_url(agent_id))
    response.append(connect)
    return Response(content=str(response), media_type="application/xml")


@app.post("/webhooks/twilio/status/{agent_id}")
async def twilio_status_webhook(agent_id: UUID, request: Request, session: AsyncSession = Depends(get_db)) -> Response:
    form = {key: value for key, value in (await request.form()).items()}
    await _validate_twilio_request(request, form)
    call_sid, call_status = form.get("CallSid"), form.get("CallStatus")
    if call_sid and call_status:
        call = await session.scalar(select(CallSession).where(CallSession.twilio_call_sid == call_sid, CallSession.agent_id == agent_id))
        if call:
            call.status = call_status
            await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.websocket("/webhooks/twilio/media/{agent_id}")
async def twilio_media_websocket(websocket: WebSocket, agent_id: UUID) -> None:
    await run_twilio_media_stream(websocket, agent_id)
