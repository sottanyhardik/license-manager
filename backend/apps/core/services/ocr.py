"""Optional OCR for scanned PDFs (pdf2image + pytesseract, both already project dependencies). Never raises."""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def ocr_pdf_pages(pdf_bytes: bytes, *, dpi: int = 300) -> list[str]:
    """One text string per page; [] when OCR tooling is missing or the PDF cannot be rasterised."""
    try:
        from pdf2image import convert_from_bytes
        import pytesseract
    except ImportError:
        return []
    try:
        images = convert_from_bytes(pdf_bytes, dpi=dpi)
    except Exception:  # noqa: BLE001 - poppler missing / corrupt PDF
        logger.warning("OCR rasterisation failed", exc_info=True)
        return []
    pages = []
    for img in images:
        try:
            pages.append(pytesseract.image_to_string(img, lang="eng"))
        except Exception:  # noqa: BLE001
            pages.append("")
    return pages
