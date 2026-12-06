from __future__ import annotations

import csv
import io
import re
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

        if settings.tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
        text = pytesseract.image_to_string(Image.open(io.BytesIO(content)))
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail="Image OCR is unavailable. Install Tesseract OCR and set TESSERACT_CMD if it is not on PATH.",
        ) from exc
    return text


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
