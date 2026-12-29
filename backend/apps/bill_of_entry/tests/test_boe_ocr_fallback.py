"""P2: a scanned BOE (no text layer) falls back to OCR; text PDFs never touch OCR; no tooling = unchanged behaviour."""
import io
from unittest import mock

from pypdf import PdfWriter

from apps.bill_of_entry.parsers import boe_pdf

OCR = "apps.bill_of_entry.parsers.boe_pdf.ocr_pdf_pages"


def _blank_pdf(pages=2):
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_scanned_pdf_uses_ocr_text():
    with mock.patch(OCR, return_value=["BE No 1234567", "page two"]) as ocr:
        pages = boe_pdf.extract_pages(io.BytesIO(_blank_pdf()))
    assert pages == ["BE No 1234567", "page two"]
    assert ocr.call_args.args[0].startswith(b"%PDF-")


def test_missing_ocr_tooling_keeps_the_blank_pages():
    with mock.patch(OCR, return_value=[]):
        pages = boe_pdf.extract_pages(io.BytesIO(_blank_pdf(3)))
    assert pages == ["", "", ""]


def test_pdf_with_a_text_layer_never_calls_ocr():
    with mock.patch(OCR) as ocr, mock.patch.object(boe_pdf, "PdfReader") as reader:
        reader.return_value.pages = [mock.Mock(extract_text=lambda: "BE No 99")]
        assert boe_pdf.extract_pages("x.pdf") == ["BE No 99"]
    ocr.assert_not_called()
