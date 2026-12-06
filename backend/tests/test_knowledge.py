from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from backend.app.services.knowledge import extract_media_text


class ExtractMediaTextTests(IsolatedAsyncioTestCase):
    @patch("backend.app.services.knowledge.transcribe_audio", new_callable=AsyncMock)
    async def test_video_files_are_transcribed(self, transcribe_audio: AsyncMock) -> None:
        transcribe_audio.return_value = "Transcript text"

        result = await extract_media_text("clip.MP4", b"video bytes")

        self.assertEqual(result, ("Transcript text", "transcription"))
        transcribe_audio.assert_awaited_once_with(b"video bytes")

    async def test_existing_text_extraction_remains_available(self) -> None:
        result = await extract_media_text("notes.txt", b"Business notes")

        self.assertEqual(result, ("Business notes", "text"))
