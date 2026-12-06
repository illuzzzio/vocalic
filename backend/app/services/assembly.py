from __future__ import annotations

from collections.abc import Sequence

import assemblyai as aai
import httpx
from fastapi import HTTPException, status

from ..config import settings


def _require_key() -> str:
    key = settings.assembly_key
    if not key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ASSEMBLYAI_API_KEY is not configured.",
        )
    return key


async def transcribe_audio(audio: bytes) -> str:
    """Transcribe an uploaded audio turn with AssemblyAI."""

    transcriber = aai.AsyncTranscriber(api_key=_require_key())
    transcript = await transcriber.transcribe(audio)
    if transcript.status == aai.TranscriptStatus.error:
        raise HTTPException(status_code=422, detail=f"AssemblyAI could not transcribe audio: {transcript.error}")
    return (transcript.text or "").strip()


async def generate_reply(messages: Sequence[dict[str, str]]) -> str:
    """Use the AssemblyAI OpenAI-compatible LLM Gateway without exposing its key."""

    async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0)) as client:
        response = await client.post(
            settings.assemblyai_llm_endpoint,
            headers={"Authorization": _require_key(), "Content-Type": "application/json"},
            json={
                "model": settings.assemblyai_llm_model,
                "messages": list(messages),
                "max_tokens": 350,
                "temperature": 0.35,
            },
        )
    if response.is_error:
        raise HTTPException(status_code=502, detail="AssemblyAI LLM Gateway could not complete the response.")
    try:
        message = response.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="AssemblyAI returned an unexpected LLM response.") from exc
    return str(message).strip()


async def synthesize_browser_audio(text: str, voice_id: str, language: str) -> bytes:
    """Create compact MP3 bytes suitable for an authenticated browser response."""

    def _synthesize() -> bytes:
        config = aai.TTSConfig(
            voice_id=voice_id,
            language=language,
            encoding=aai.TTSEncoding.mp3,
        )
        return aai.TextToSpeech(api_key=_require_key()).synthesize(text, config).audio

    import asyncio

    return await asyncio.to_thread(_synthesize)


async def synthesize_telephony_audio(text: str, voice_id: str, language: str) -> bytes:
    """Produce 8kHz mu-law raw audio, which Twilio bidirectional streams accept."""

    def _synthesize() -> bytes:
        config = aai.TTSConfig(
            voice_id=voice_id,
            language=language,
            sample_rate=8000,
            encoding=aai.TTSEncoding.pcm_mulaw,
            container=aai.TTSContainer.raw,
        )
        return aai.TextToSpeech(api_key=_require_key()).synthesize(text, config).audio

    import asyncio

    return await asyncio.to_thread(_synthesize)
