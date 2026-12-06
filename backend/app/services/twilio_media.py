from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from assemblyai.streaming.v3 import (
    AsyncRealTimeTranscriber,
    Encoding,
    RealTimeEvents,
    RealTimeParameters,
    SpeechModel,
)

from ..config import settings
from ..database import SessionLocal
from ..models import Agent, CallSession
from .agent import answer_agent
from .assembly import synthesize_telephony_audio


logger = logging.getLogger(__name__)


async def _load_public_agent(session: AsyncSession, agent_id: UUID) -> Agent | None:
    return await session.scalar(select(Agent).where(Agent.id == agent_id, Agent.is_active.is_(True)))


async def _store_call_transcript(call_sid: str | None, transcript: list[dict[str, str]], status: str) -> None:
    if not call_sid or SessionLocal is None:
        return
    async with SessionLocal() as session:
        call = await session.scalar(select(CallSession).where(CallSession.twilio_call_sid == call_sid))
        if call:
            call.transcript = transcript
            call.status = status
            await session.commit()


async def run_twilio_media_stream(websocket: WebSocket, agent_id: UUID) -> None:
    """Bridge Twilio's 8kHz mu-law Media Stream to AssemblyAI STT/LLM/TTS."""

    if SessionLocal is None or not settings.assembly_key:
        await websocket.close(code=1011)
        return

    async with SessionLocal() as session:
        agent = await _load_public_agent(session, agent_id)
    if agent is None:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    send_lock = asyncio.Lock()
    stream_sid: str | None = None
    call_sid: str | None = None
    history: list[dict[str, str]] = []
    reply_task: asyncio.Task[None] | None = None

    async def send_twilio(payload: dict[str, Any]) -> None:
        async with send_lock:
            await websocket.send_text(json.dumps(payload))

    async def speak_turn(text: str) -> None:
        nonlocal history
        try:
            async with SessionLocal() as reply_session:
                reply, _ = await answer_agent(reply_session, agent, text, history)
            history.extend([{"role": "user", "content": text}, {"role": "assistant", "content": reply}])
            history = history[-8:]
            audio = await synthesize_telephony_audio(reply, agent.voice_profile.provider_voice_id, agent.voice_profile.language)
            if not stream_sid:
                return
            # Twilio accepts base64 mu-law. 160 bytes is one 20ms 8kHz phone-audio frame.
            for offset in range(0, len(audio), 160):
                await send_twilio(
                    {
                        "event": "media",
                        "streamSid": stream_sid,
                        "media": {"payload": base64.b64encode(audio[offset : offset + 160]).decode("ascii")},
                    }
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Could not generate a phone-agent turn")

    async def on_turn(_: AsyncRealTimeTranscriber, event: Any) -> None:
        nonlocal reply_task
        if not getattr(event, "end_of_turn", False) or not getattr(event, "transcript", "").strip():
            return
        if reply_task and not reply_task.done():
            reply_task.cancel()
        reply_task = asyncio.create_task(speak_turn(event.transcript.strip()))

    async def on_speech_started(_: AsyncRealTimeTranscriber, __: Any) -> None:
        nonlocal reply_task
        if reply_task and not reply_task.done():
            reply_task.cancel()
        if stream_sid:
            await send_twilio({"event": "clear", "streamSid": stream_sid})

    transcriber = AsyncRealTimeTranscriber(api_key=settings.assembly_key)
    transcriber.on(RealTimeEvents.Turn, on_turn)
    transcriber.on(RealTimeEvents.SpeechStarted, on_speech_started)

    try:
        await transcriber.connect(
            RealTimeParameters(
                sample_rate=8000,
                encoding=Encoding.pcm_mulaw,
                speech_model=SpeechModel.assemblyai_stt_3_7_realtime_agent,
                include_partial_turns=True,
            )
        )
        while True:
            message = json.loads(await websocket.receive_text())
            event = message.get("event")
            if event == "start":
                stream_sid = message.get("start", {}).get("streamSid")
                call_sid = message.get("start", {}).get("callSid")
            elif event == "media":
                encoded = message.get("media", {}).get("payload")
                if encoded:
                    await transcriber.stream(base64.b64decode(encoded))
            elif event == "stop":
                break
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("Twilio Media Stream failed")
    finally:
        if reply_task and not reply_task.done():
            reply_task.cancel()
        await transcriber.disconnect(terminate=True)
        await _store_call_transcript(call_sid, history, "completed")
