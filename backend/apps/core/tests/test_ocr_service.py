from unittest import mock

from apps.core.services import ocr


def test_returns_empty_when_rasterising_fails():
    with mock.patch("pdf2image.convert_from_bytes", side_effect=RuntimeError("no poppler")):
        assert ocr.ocr_pdf_pages(b"%PDF-1.4") == []


def test_one_string_per_page_and_a_bad_page_does_not_stop_the_rest():
    def fake(img, lang):
        if img == "bad":
            raise RuntimeError("tesseract")
        return f"text-{img}"

    with mock.patch("pdf2image.convert_from_bytes", return_value=["a", "bad", "c"]), mock.patch("pytesseract.image_to_string", side_effect=fake):
        assert ocr.ocr_pdf_pages(b"%PDF-1.4") == ["text-a", "", "text-c"]
