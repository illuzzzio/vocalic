import io
from unittest import IsolatedAsyncioTestCase
from unittest import TestCase
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from PIL import Image

from backend.app.services.knowledge import extract_media_text, extract_text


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


class ImageOcrTests(TestCase):
    def test_image_ocr_reports_missing_tesseract_as_server_configuration(self) -> None:
        with (
            patch("backend.app.services.knowledge.settings.tesseract_cmd", None),
            patch("backend.app.services.knowledge.shutil.which", return_value=None),
            patch("backend.app.services.knowledge.Path.is_file", return_value=False),
        ):
            with self.assertRaises(HTTPException) as raised:
                extract_text("image.png", b"image bytes")

        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("Tesseract is not installed", raised.exception.detail)

    def test_image_ocr_extracts_text_when_engine_is_available(self) -> None:
        image_bytes = io.BytesIO()
        Image.new("RGB", (4, 4), "white").save(image_bytes, format="PNG")

        with (
            patch("backend.app.services.knowledge._find_tesseract", return_value="tesseract"),
            patch("pytesseract.image_to_string", return_value="Recognized text"),
        ):
            result = extract_text("image.png", image_bytes.getvalue())

        self.assertEqual(result, ("Recognized text", "ocr"))
