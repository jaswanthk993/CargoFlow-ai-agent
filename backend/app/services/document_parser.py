"""Multi-format shipping document validation, magic-byte checks, and text/table parsing."""

import csv
import hashlib
import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import threading
import zipfile

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)
_IMAGE_LOCK = threading.Lock()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".png", ".jpg", ".jpeg", ".csv"}
EXTENSION_MIME_MAP: dict[str, set[str]] = {
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/octet-stream",
    },
    ".png": {"image/png", "application/octet-stream"},
    ".jpg": {"image/jpeg", "application/octet-stream"},
    ".jpeg": {"image/jpeg", "application/octet-stream"},
    ".csv": {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel", "application/octet-stream"},
}


@dataclass
class ParsedDocumentContent:
    """Extracted text chunks with page/sheet provenance and optional image bytes."""

    text: str
    page_texts: list[tuple[int, str]]
    image_attachment: tuple[bytes, str] | None = None


def compute_sha256(content: bytes) -> str:
    """Return SHA-256 hex checksum of uploaded bytes."""
    return hashlib.sha256(content).hexdigest()


def _verify_magic_signature(ext: str, content: bytes) -> None:
    """Verify file magic bytes match the declared extension (never trust client MIME alone)."""
    if ext == ".pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            raise AppError(
                "Invalid PDF signature: file content does not match .pdf format.",
                status_code=400,
                code="invalid_file_signature",
            )
        return

    if ext in {".docx", ".xlsx"}:
        if not content.startswith(b"PK\x03\x04"):
            raise AppError(
                f"Invalid {ext.upper()} signature: expected ZIP container.",
                status_code=400,
                code="invalid_file_signature",
            )
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                infos = zf.infolist()
                if len(infos) > 1000:
                    raise AppError(
                        "Archive contains too many entries.",
                        status_code=400,
                        code="archive_too_large",
                    )
                total_uncompressed = sum(info.file_size for info in infos)
                total_compressed = sum(max(info.compress_size, 0) for info in infos)
                if total_uncompressed > 100 * 1024 * 1024:
                    raise AppError(
                        "Archive expands beyond safe decompression limits.",
                        status_code=400,
                        code="archive_too_large",
                    )
                if total_compressed > 0 and (total_uncompressed / total_compressed) > 100:
                    raise AppError(
                        "Archive compression ratio exceeds safe limits.",
                        status_code=400,
                        code="archive_too_large",
                    )
                names = set(zf.namelist())
                expected_prefix = "word/" if ext == ".docx" else "xl/"
                if not any(name.startswith(expected_prefix) for name in names):
                    raise AppError(
                        f"Archive structure does not match valid {ext.upper()} document.",
                        status_code=400,
                        code="invalid_file_signature",
                    )
        except AppError:
            raise
        except zipfile.BadZipFile as exc:
            raise AppError(
                f"Corrupted {ext.upper()} ZIP container.",
                status_code=400,
                code="invalid_file_signature",
            ) from exc
        return

    if ext == ".png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AppError(
                "Invalid PNG file signature.",
                status_code=400,
                code="invalid_file_signature",
            )
        return

    if ext in {".jpg", ".jpeg"}:
        if not content.startswith(b"\xff\xd8\xff"):
            raise AppError(
                "Invalid JPEG file signature.",
                status_code=400,
                code="invalid_file_signature",
            )
        return

    if ext == ".csv":
        if b"\x00" in content:
            raise AppError(
                "Invalid CSV content: binary null bytes detected.",
                status_code=400,
                code="invalid_file_signature",
            )


def validate_upload(filename: str, mime_type: str | None, content: bytes) -> tuple[str, str]:
    """Validate sanitized filename, extension, MIME pairing, size limit, and magic-byte signature."""
    raw_name = "".join(ch for ch in (filename or "upload") if ord(ch) >= 32 and ch != "\x7f")
    clean_name = Path(raw_name).name.replace('"', "").strip()
    if not clean_name or clean_name in {".", ".."}:
        clean_name = "upload"
    ext = Path(clean_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
            status_code=400,
            code="unsupported_file_type",
        )

    normalized_mime = (mime_type or "application/octet-stream").split(";")[0].strip().lower()
    allowed_mimes = EXTENSION_MIME_MAP.get(ext, set())
    if normalized_mime not in allowed_mimes:
        raise AppError(
            f"MIME type '{normalized_mime}' is not valid for '{ext}' files.",
            status_code=400,
            code="unsupported_mime_type",
        )

    if not content:
        raise AppError("Uploaded file is empty.", status_code=400, code="empty_file")

    max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise AppError(
            f"File size exceeds maximum limit of {get_settings().max_upload_size_mb} MB.",
            status_code=413,
            code="file_too_large",
        )

    _verify_magic_signature(ext, content)
    return clean_name, normalized_mime


def parse_document_bytes(filename: str, mime_type: str, content: bytes) -> ParsedDocumentContent:
    """Extract text/tables from PDF, DOCX, XLSX, CSV, or validate images for OCR/vision."""
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        return _parse_pdf(content)
    if ext == ".docx":
        return _parse_docx(content)
    if ext == ".xlsx":
        return _parse_xlsx(content)
    if ext == ".csv":
        return _parse_csv(content)
    if ext in {".png", ".jpg", ".jpeg"}:
        return _parse_image(ext, mime_type, content)

    raise AppError(f"Unsupported extension '{ext}'", status_code=400, code="unsupported_file_type")


def _parse_pdf(content: bytes) -> ParsedDocumentContent:
    import pymupdf

    settings = get_settings()
    try:
        doc = pymupdf.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable PDF: {exc}") from exc

    try:
        if doc.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")
        if len(doc) > settings.max_pdf_pages:
            raise ValueError(
                f"PDF exceeds maximum allowed page limit ({settings.max_pdf_pages} pages)."
            )

        pages: list[tuple[int, str]] = []
        for idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            pages.append((idx, text))
        combined = "\n\n".join(f"[Page {p}]\n{t}" for p, t in pages if t)
        if not combined:
            ocr_pages: list[tuple[int, str]] = []
            first_page_png = b""
            for idx, page in enumerate(doc, start=1):
                pix = page.get_pixmap(dpi=150)
                if pix.width * pix.height > settings.max_image_pixels:
                    raise ValueError("Rendered PDF page exceeds maximum safe pixel limit.")
                png_bytes = pix.tobytes("png")
                if idx == 1:
                    first_page_png = png_bytes
                ocr_text = run_local_ocr(png_bytes)
                if ocr_text:
                    ocr_pages.append((idx, ocr_text))
            ocr_combined = "\n\n".join(f"[Page {p}]\n{t}" for p, t in ocr_pages if t)
            return ParsedDocumentContent(
                text=ocr_combined,
                page_texts=ocr_pages or pages,
                image_attachment=(first_page_png, "image/png") if first_page_png else None,
            )
        return ParsedDocumentContent(text=combined, page_texts=pages)
    finally:
        doc.close()


def _parse_docx(content: bytes) -> ParsedDocumentContent:
    from docx import Document as DocxDocument

    try:
        doc = DocxDocument(io.BytesIO(content))
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable DOCX: {exc}") from exc

    lines: list[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            lines.append(p.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                lines.append(": ".join(cells) if len(cells) == 2 else " | ".join(cells))
    text = "\n".join(lines)
    return ParsedDocumentContent(text=f"[Page 1]\n{text}" if text else "", page_texts=[(1, text)])


def _parse_xlsx(content: bytes) -> ParsedDocumentContent:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable XLSX: {exc}") from exc

    try:
        pages: list[tuple[int, str]] = []
        for idx, sheet_name in enumerate(wb.sheetnames[:25], start=1):
            sheet = wb[sheet_name]
            rows_text: list[str] = [f"Sheet: {sheet_name}"]
            for row_idx, row in enumerate(sheet.iter_rows(values_only=True)):
                if row_idx >= 5000:
                    break
                vals = [str(v).strip() for v in row if v is not None and str(v).strip()]
                if vals:
                    rows_text.append(": ".join(vals) if len(vals) == 2 else " | ".join(vals))
            pages.append((idx, "\n".join(rows_text)))
        combined = "\n\n".join(f"[Page {p}]\n{t}" for p, t in pages if t)
        return ParsedDocumentContent(text=combined, page_texts=pages)
    finally:
        wb.close()


def _parse_csv(content: bytes) -> ParsedDocumentContent:
    try:
        decoded = content.decode("utf-8")
    except UnicodeDecodeError:
        decoded = content.decode("latin-1")
    reader = csv.reader(io.StringIO(decoded))
    lines: list[str] = []
    for idx, row in enumerate(reader):
        if idx >= 5000:
            break
        vals = [cell.strip() for cell in row if cell.strip()]
        if vals:
            lines.append(": ".join(vals) if len(vals) == 2 else " | ".join(vals))
    text = "\n".join(lines)
    return ParsedDocumentContent(text=f"[Page 1]\n{text}" if text else "", page_texts=[(1, text)])


def _parse_image(ext: str, mime_type: str, content: bytes) -> ParsedDocumentContent:
    from PIL import Image

    max_pixels = get_settings().max_image_pixels
    try:
        with _IMAGE_LOCK:
            previous_max_pixels = Image.MAX_IMAGE_PIXELS
            Image.MAX_IMAGE_PIXELS = max_pixels
            try:
                with Image.open(io.BytesIO(content)) as img:
                    width, height = img.size
                    if width * height > max_pixels:
                        raise ValueError(f"Image dimensions ({width}x{height}) exceed safe pixel limit.")
                    img.verify()
            finally:
                Image.MAX_IMAGE_PIXELS = previous_max_pixels
    except Exception as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc}") from exc

    resolved_mime = "image/png" if ext == ".png" else "image/jpeg"
    if mime_type in {"image/png", "image/jpeg"}:
        resolved_mime = mime_type

    ocr_text = run_local_ocr(content)
    wrapped = f"[Page 1]\n{ocr_text}" if ocr_text else ""
    return ParsedDocumentContent(
        text=wrapped,
        page_texts=[(1, ocr_text)] if ocr_text else [],
        image_attachment=(content, resolved_mime),
    )


@lru_cache(maxsize=1)
def _get_rapidocr_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def run_local_ocr(image_bytes: bytes) -> str:
    """Run 100% local offline ONNX OCR on PNG/JPEG image bytes."""
    if not image_bytes:
        return ""
    try:
        engine = _get_rapidocr_engine()
        result, _ = engine(image_bytes)
        if not result:
            return ""
        lines = [str(item[1]).strip() for item in result if len(item) >= 2 and str(item[1]).strip()]
        return "\n".join(lines)
    except Exception as exc:
        logger.warning("Local RapidOCR failed", extra={"extra_fields": {"error": str(exc)}})
        return ""
