from __future__ import annotations

import csv
import io
import os
import re
import shutil
from pathlib import Path

from docx import Document
from fastapi import HTTPException
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader

from ..config import settings
from .assembly import transcribe_audio


TEXT_EXTENSIONS = {".txt", ".md", ".json", ".xml", ".html", ".log"}
CSV_EXTENSIONS = {".csv", ".tsv"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v"}


def extract_text(filename: str, content: bytes) -> tuple[str, str]:
    """Extract searchable text from the supported knowledge-base formats."""

    extension = Path(filename).suffix.lower()
    if extension in TEXT_EXTENSIONS:
        return _decode_text(content), "text"
    if extension in CSV_EXTENSIONS:
        delimiter = "\t" if extension == ".tsv" else ","
        rows = csv.reader(io.StringIO(_decode_text(content)), delimiter=delimiter)
        return "\n".join(" | ".join(cell.strip() for cell in row) for row in rows), "spreadsheet"
    if extension == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(content))
            return "\n".join(page.extract_text() or "" for page in reader.pages), "pdf"
        except Exception as exc:
            raise HTTPException(status_code=422, detail="The PDF could not be read. Upload an unencrypted, text-readable PDF.") from exc
    if extension == ".docx":
        try:
            document = Document(io.BytesIO(content))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            for table in document.tables:
                for row in table.rows:
                    text += "\n" + " | ".join(cell.text.strip() for cell in row.cells)
            return text, "docx"
        except Exception as exc:
            raise HTTPException(status_code=422, detail="The Word document could not be read.") from exc
    if extension in {".xlsx", ".xlsm"}:
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            lines: list[str] = []
            for sheet in workbook.worksheets:
                lines.append(f"Sheet: {sheet.title}")
                for row in sheet.iter_rows(values_only=True):
                    values = [str(value).strip() for value in row if value is not None and str(value).strip()]
                    if values:
                        lines.append(" | ".join(values))
            return "\n".join(lines), "spreadsheet"
        except Exception as exc:
            raise HTTPException(status_code=422, detail="The spreadsheet could not be read.") from exc
    if extension in IMAGE_EXTENSIONS:
        return _extract_image_text(content), "ocr"
    raise HTTPException(
        status_code=415,
        detail="Unsupported file. Upload PDF, DOCX, CSV/TSV, XLSX, TXT/MD, PNG/JPG/WebP images, or MP4/MOV/WebM/M4V video.",
    )


async def extract_media_text(filename: str, content: bytes) -> tuple[str, str]:
    if Path(filename).suffix.lower() in VIDEO_EXTENSIONS:
        return await transcribe_audio(content), "transcription"
    return extract_text(filename, content)


def _decode_text(content: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise HTTPException(status_code=422, detail="The text file encoding could not be read.")


def _extract_image_text(content: bytes) -> str:
    try:
        import pytesseract
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="Image OCR requires the pytesseract Python package.") from exc

    if settings.tesseract_cmd and not Path(settings.tesseract_cmd).expanduser().is_file():
        raise HTTPException(status_code=503, detail="TESSERACT_CMD does not point to an existing executable.")
    command = _find_tesseract()
    if not command:
        raise HTTPException(
            status_code=503,
            detail="Image OCR is unavailable because Tesseract is not installed. Install Tesseract OCR or set TESSERACT_CMD.",
        )
    pytesseract.pytesseract.tesseract_cmd = command

    try:
        with Image.open(io.BytesIO(content)) as image:
            return pytesseract.image_to_string(image.convert("RGB")).strip()
    except pytesseract.TesseractNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Tesseract could not be started. Check TESSERACT_CMD.") from exc
    except (OSError, ValueError, pytesseract.TesseractError) as exc:
        raise HTTPException(status_code=422, detail="The image could not be read by OCR.") from exc


def _find_tesseract() -> str | None:
    if settings.tesseract_cmd:
        configured = Path(settings.tesseract_cmd).expanduser()
        return str(configured) if configured.is_file() else None

    command = shutil.which("tesseract")
    if command:
        return command
    if os.name == "nt":
        default_install = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if default_install.is_file():
            return str(default_install)
    return None


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 180) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    chunks: list[str] = []
    cursor = 0
    while cursor < len(cleaned):
        end = min(len(cleaned), cursor + chunk_size)
        if end < len(cleaned):
            sentence_end = max(cleaned.rfind(". ", cursor, end), cleaned.rfind("? ", cursor, end), cleaned.rfind("! ", cursor, end))
            if sentence_end > cursor + chunk_size // 2:
                end = sentence_end + 1
        chunks.append(cleaned[cursor:end].strip())
        if end == len(cleaned):
            break
        cursor = max(end - overlap, cursor + 1)
    return chunks
