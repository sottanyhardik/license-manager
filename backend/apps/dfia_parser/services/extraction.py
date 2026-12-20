"""Multi-engine page extraction: PyMuPDF text -> pdfplumber tables -> Tesseract OCR (only when needed)."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

from django.conf import settings

MIN_TEXT_CHARS = 40  # a page with fewer extractable characters is treated as scanned


class PdfUnreadable(Exception):
    """Corrupted, encrypted or unsupported PDF (message is stored in the log)."""


@dataclass
class PageResult:
    number: int
    kind: str  # TEXT | SCANNED | MIXED | BLANK
    engine: str
    text: str = ""
    ocr_confidence: float | None = None
    tables: list = field(default_factory=list)


ROTATE_BELOW_CONF = 60  # mean word confidence under this triggers the orientation retry


def _ocr_image(img):
    """OCR; if confidence is poor, retry rotated 90/270/180 (sideways scans) and keep the best."""
    best = _ocr_once(img)
    if best[1] is None or best[1] < ROTATE_BELOW_CONF:
        for angle in (90, 270, 180):
            cand = _ocr_once(img.rotate(angle, expand=True))
            if cand[1] is not None and (best[1] is None or cand[1] > best[1]):
                best = cand
    return best


def _ocr_once(img):
    """Preprocess (grayscale + autocontrast + upscale small scans) and OCR. Returns (text, mean_conf)."""
    import pytesseract
    from PIL import ImageOps

    g = ImageOps.autocontrast(img.convert("L"))
    if g.width < 1500:
        g = g.resize((g.width * 2, g.height * 2))
    langs = getattr(settings, "DFIA_PARSER_OCR_LANGS", "eng+hin")
    data = pytesseract.image_to_data(g, lang=langs, config="--psm 6", output_type=pytesseract.Output.DICT)
    words, confs, lines = [], [], {}
    for i, w in enumerate(data["text"]):
        if not w.strip():
            continue
        c = float(data["conf"][i])
        if c >= 0:
            confs.append(c)
        lines.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(w)
    text = "\n".join(" ".join(ws) for ws in lines.values())
    return text, (sum(confs) / len(confs) if confs else None)


def _tables(plumber_page) -> list:
    try:
        return [t for t in plumber_page.extract_tables() if t]
    except Exception:  # table detection is best-effort; never fails the page
        return []


def extract_pages(path: str, ocr_dpi: int = 300):
    """Yield PageResult per page, one at a time (low memory). Raises PdfUnreadable for the whole file."""
    import pymupdf

    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise PdfUnreadable(f"cannot open: {exc}") from exc
    try:
        if doc.needs_pass:
            raise PdfUnreadable("encrypted (password required)")
        if doc.page_count == 0:
            raise PdfUnreadable("no pages")
        try:
            import pdfplumber
            plumber = pdfplumber.open(path)
        except Exception:
            plumber = None
        try:
            for i in range(doc.page_count):
                yield _extract_one(doc, plumber, i, ocr_dpi)
        finally:
            if plumber:
                plumber.close()
    finally:
        doc.close()


def _extract_one(doc, plumber, i: int, ocr_dpi: int) -> PageResult:
    import pymupdf
    from PIL import Image

    try:
        page = doc[i]
        text = page.get_text("text") or ""
        has_images = bool(page.get_images())
        if len(text.strip()) >= MIN_TEXT_CHARS:
            tables = _tables(plumber.pages[i]) if plumber else []
            return PageResult(i + 1, "MIXED" if has_images else "TEXT", "pymupdf", text, tables=tables)
        if not has_images and not page.get_drawings():
            return PageResult(i + 1, "BLANK", "pymupdf", text)
        pix = page.get_pixmap(dpi=ocr_dpi)  # render only when OCR is required
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        ocr_text, conf = _ocr_image(img)
        kind = "SCANNED" if has_images else "BLANK"
        return PageResult(i + 1, kind if ocr_text.strip() else "BLANK", "tesseract", ocr_text, conf)
    except PdfUnreadable:
        raise
    except Exception as exc:
        raise PdfUnreadable(f"page {i + 1}: {exc}") from exc
