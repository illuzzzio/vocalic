import asyncio
from collections.abc import AsyncIterator, Iterator
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

from backend.app.services.assembly import _stream_chat_response, stream_agent_response


class FakeTTSSession:
    def __init__(self) -> None:
        self.connect_count = 0
        self.segments: list[str] = []
        self.cancel_count = 0
        self.closed = False

    def connect(self) -> None:
        self.connect_count += 1

    def speak(self, text: str) -> Iterator[bytes]:
        self.segments.append(text)
        yield b"\x00\x00\x01\x00"

    def cancel(self) -> None:
        self.cancel_count += 1

    def close(self) -> None:
        self.closed = True


class AssemblyStreamingTests(IsolatedAsyncioTestCase):
    async def test_llm_sse_deltas_are_yielded_as_text(self) -> None:
        body = (
            'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":" there."}}]}\n\n'
            "data: [DONE]\n\n"
        )
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, content=body.encode())
            if request.method == "POST"
            else httpx.Response(405)
        )

        async with httpx.AsyncClient(transport=transport) as client:
            with patch("backend.app.services.assembly._require_key", return_value="test-key"):
                result = [delta async for delta in _stream_chat_response(client, [{"role": "user", "content": "Hi"}])]

        self.assertEqual(result, ["Hello", " there."])

    async def test_tts_audio_is_emitted_while_llm_is_still_streaming(self) -> None:
        async def fake_llm(messages: list[dict[str, str]]) -> AsyncIterator[str]:
            self.assertEqual(messages, [])
            yield "First sentence. "
            await asyncio.sleep(0.05)
            yield "Second sentence."

        session = FakeTTSSession()
        with patch("backend.app.services.assembly.generate_reply_stream", fake_llm):
            events = [
                event_data
                async for event_data in stream_agent_response([], session)
            ]

        event_names = [name for name, _ in events]
        second_sentence_index = next(
            index for index, (name, data) in enumerate(events)
            if name == "text" and data.get("text") == "Second sentence."
        )
        self.assertLess(event_names.index("audio"), second_sentence_index)
        self.assertEqual(session.connect_count, 1)
        self.assertEqual(session.segments, ["First sentence.", "Second sentence."])
        self.assertEqual(events[-1][0], "complete")
        self.assertIsNotNone(events[-1][1]["first_audio_ms"])
        self.assertTrue(session.closed)

    async def test_closing_stream_cancels_the_tts_session(self) -> None:
        async def slow_llm(messages: list[dict[str, str]]) -> AsyncIterator[str]:
            self.assertEqual(messages, [])
            yield "One short phrase"
            await asyncio.sleep(10)

        session = FakeTTSSession()
        with patch("backend.app.services.assembly.generate_reply_stream", slow_llm):
            stream = stream_agent_response([], session)
            await anext(stream)
            await anext(stream)
            await stream.aclose()

        self.assertEqual(session.cancel_count, 1)
        self.assertTrue(session.closed)
