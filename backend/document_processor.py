import logging
from pathlib import Path

from pypdf import PdfReader
from docx import Document

from .config import MAX_OCR_PAGES

IMAGE_TYPES = {".png", ".jpg", ".jpeg"}
SUPPORTED = {".pdf", ".docx", ".txt"} | IMAGE_TYPES
MIN_PAGE_TEXT = 40  # a PDF page with less text than this is treated as scanned

_ocr_engine = None


class OCRUnavailable(RuntimeError):
    pass


def _get_ocr():
    """Load the OCR engine once, the first time a scanned page needs it."""
    global _ocr_engine
    if _ocr_engine is None:
        try:
            from rapidocr import RapidOCR
        except ImportError as exc:
            raise OCRUnavailable(
                "This file needs OCR, which isn't installed. Run: pip install -r requirements.txt"
            ) from exc
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        _ocr_engine = RapidOCR()
    return _ocr_engine


def _ocr_pil(image) -> str:
    import numpy as np
    result = _get_ocr()(np.array(image.convert("RGB")))
    texts = getattr(result, "txts", None)
    return "\n".join(texts).strip() if texts else ""


def _ocr_pdf_page(pdf_doc, index: int) -> str:
    page = pdf_doc[index]
    return _ocr_pil(page.render(scale=2).to_pil())


def extract_pages(path: Path) -> list[tuple[int, str]]:
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = [(i + 1, (page.extract_text() or "").strip()) for i, page in enumerate(reader.pages)]
        scanned = [i for i, (_, text) in enumerate(pages) if len(text) < MIN_PAGE_TEXT]
        if scanned:
            try:
                import pypdfium2 as pdfium
            except ImportError as exc:
                if all(not text for _, text in pages):
                    raise OCRUnavailable(
                        "This PDF looks scanned and needs OCR. Run: pip install -r requirements.txt"
                    ) from exc
                return pages
            pdf_doc = pdfium.PdfDocument(str(path))
            try:
                for i in scanned[:MAX_OCR_PAGES]:
                    text = _ocr_pdf_page(pdf_doc, i)
                    if len(text) > len(pages[i][1]):
                        pages[i] = (i + 1, text)
            finally:
                pdf_doc.close()
        return pages

    if suffix == ".docx":
        doc = Document(str(path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        # DOCX has no reliable page mapping without rendering, so use section 1.
        return [(1, "\n".join(paragraphs))]

    if suffix == ".txt":
        return [(1, path.read_text(encoding="utf-8", errors="replace").strip())]

    if suffix in IMAGE_TYPES:
        from PIL import Image
        with Image.open(path) as img:
            return [(1, _ocr_pil(img))]

    raise ValueError("Unsupported file type. Upload PDF, DOCX, TXT, PNG or JPG.")


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    if overlap >= chunk_size:
        raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start + int(chunk_size * 0.65):
                end = boundary
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks
