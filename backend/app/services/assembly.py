from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import AsyncIterator, Iterator, Sequence
import queue
import re
import threading
import time
from typing import Protocol

import assemblyai as aai
import httpx
from fastapi import HTTPException, status

from ..config import settings


class BrowserTTSSession(Protocol):
    def connect(self) -> object: ...

    def speak(self, text: str) -> Iterator[bytes]: ...

    def cancel(self) -> None: ...

    def close(self) -> None: ...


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


async def _stream_chat_response(
    client: httpx.AsyncClient,
    messages: Sequence[dict[str, str]],
) -> AsyncIterator[str]:
    async with client.stream(
        "POST",
        settings.assemblyai_llm_endpoint,
        headers={"Authorization": _require_key(), "Content-Type": "application/json"},
        json={
            "model": settings.assemblyai_llm_model,
            "messages": list(messages),
            "max_tokens": 350,
            "temperature": 0.35,
            "stream": True,
        },
    ) as response:
        if response.is_error:
            await response.aread()
            raise HTTPException(status_code=502, detail="AssemblyAI LLM Gateway could not complete the response.")

        async for line in response.aiter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                event = json.loads(data)
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=502, detail="AssemblyAI returned an invalid streamed response.") from exc
            choices = event.get("choices") if isinstance(event, dict) else None
            if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                continue
            delta = choices[0].get("delta")
            content = delta.get("content") if isinstance(delta, dict) else None
            if isinstance(content, str) and content:
                yield content


async def generate_reply_stream(messages: Sequence[dict[str, str]]) -> AsyncIterator[str]:
    """Yield LLM text deltas from the OpenAI-compatible SSE response."""

    async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0)) as client:
        async for delta in _stream_chat_response(client, messages):
            yield delta


def create_browser_tts_session(voice_id: str, language: str) -> aai.TTSSession:
    """Create one PCM WebSocket session for an entire browser response."""

    config = aai.TTSConfig(
        voice_id=voice_id,
        language=language,
        sample_rate=24000,
        encoding=aai.TTSEncoding.pcm_s16le,
        container=aai.TTSContainer.raw,
    )
    return aai.TTSSession(config, api_key=_require_key())


def _speech_segments(buffer: str, *, final: bool = False) -> tuple[list[str], str]:
    segments: list[str] = []
    while buffer:
        boundary = re.search(r"(?<=[.!?])\s+", buffer)
        if boundary:
            end = boundary.end()
        else:
            words = list(re.finditer(r"\S+", buffer))
            if len(words) < 12:
                break
            end = words[11].end()
        segment = buffer[:end].strip()
        if segment:
            segments.append(segment)
        buffer = buffer[end:]
    if final and buffer.strip():
        segments.append(buffer.strip())
        buffer = ""
    return segments, buffer


async def stream_agent_response(
    messages: Sequence[dict[str, str]],
    tts_session: BrowserTTSSession,
) -> AsyncIterator[tuple[str, dict[str, object]]]:
    """Stream LLM text and persistent-WebSocket TTS audio concurrently."""

    loop = asyncio.get_running_loop()
    speech_queue: queue.Queue[str | None] = queue.Queue()
    output_queue: asyncio.Queue[tuple[str, dict[str, object]]] = asyncio.Queue()
    stop_tts = threading.Event()
    started_at = time.perf_counter()
    metrics: dict[str, float | None] = {"first_token_ms": None, "first_audio_ms": None}

    def publish(event: str, payload: dict[str, object]) -> None:
        loop.call_soon_threadsafe(output_queue.put_nowait, (event, payload))

    async def generate_text() -> None:
        buffer = ""
        try:
            async for delta in generate_reply_stream(messages):
                if metrics["first_token_ms"] is None:
                    metrics["first_token_ms"] = round((time.perf_counter() - started_at) * 1000, 1)
                await output_queue.put(("text", {"text": delta}))
                buffer += delta
                segments, buffer = _speech_segments(buffer)
                for segment in segments:
                    speech_queue.put(segment)
        except HTTPException as exc:
            await output_queue.put(("error", {"message": str(exc.detail)}))
        except httpx.HTTPError:
            await output_queue.put(("error", {"message": "The language service connection failed."}))
        else:
            segments, buffer = _speech_segments(buffer, final=True)
            for segment in segments:
                speech_queue.put(segment)
        finally:
            speech_queue.put(None)
            await output_queue.put(("worker_done", {}))

    def synthesize_speech() -> None:
        try:
            tts_session.connect()
            while not stop_tts.is_set():
                segment = speech_queue.get()
                if segment is None:
                    break
                try:
                    for chunk in tts_session.speak(segment):
                        if stop_tts.is_set():
                            break
                        if not chunk:
                            continue
                        if metrics["first_audio_ms"] is None:
                            metrics["first_audio_ms"] = round((time.perf_counter() - started_at) * 1000, 1)
                        publish("audio", {"data": base64.b64encode(chunk).decode("ascii")})
                except (aai.TTSError, RuntimeError):
                    publish("error", {"message": "AssemblyAI could not synthesize the streamed reply."})
                    break
        except (aai.TTSError, RuntimeError):
            publish("error", {"message": "AssemblyAI could not connect its streaming speech session."})
        finally:
            tts_session.close()
            publish("worker_done", {})

    yield "meta", {"sample_rate": 24000}
    tts_thread = threading.Thread(target=synthesize_speech, name="vocalic-tts-stream", daemon=True)
    tts_thread.start()
    generation_task = asyncio.create_task(generate_text())
    completed_workers = 0
    completed = False
    try:
        while completed_workers < 2:
            event, payload = await output_queue.get()
            if event == "worker_done":
                completed_workers += 1
            else:
                yield event, payload
        completed = True
        await generation_task
        await asyncio.to_thread(tts_thread.join)
        yield "complete", {
            "first_token_ms": metrics["first_token_ms"],
            "first_audio_ms": metrics["first_audio_ms"],
            "total_response_ms": round((time.perf_counter() - started_at) * 1000, 1),
        }
    finally:
        if not completed:
            stop_tts.set()
            speech_queue.put(None)
            try:
                await asyncio.to_thread(tts_session.cancel)
            except (aai.TTSError, RuntimeError):
                pass
        if not generation_task.done():
            generation_task.cancel()
        await asyncio.gather(generation_task, return_exceptions=True)
        if tts_thread.is_alive():
            await asyncio.to_thread(tts_thread.join, 12)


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
