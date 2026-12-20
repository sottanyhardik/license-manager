import threading
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase, override_settings

from apps.dfia_parser.models import ParserDocument, ParserImportItem, Status
from apps.dfia_parser.services import discovery, evidence, extraction, pipeline, validation
from apps.license.models import LicenseDetailsModel

from . import pdfs


class Base(TestCase):
    def setUp(self):
        import tempfile, pathlib
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)

    def run_one(self, name="a.pdf"):
        discovery.scan([str(self.root)])
        doc = ParserDocument.objects.get(original_filename=name)
        pipeline.process(doc.pk)
        doc.refresh_from_db()
        return doc


class DiscoveryTests(Base):
    def test_recursive_hash_duplicates_and_change(self):
        (self.root / "sub" / "deep").mkdir(parents=True)
        pdfs.text_pdf(self.root / "a.pdf", ["hello world " * 10])
        (self.root / "sub" / "deep" / "copy.pdf").write_bytes((self.root / "a.pdf").read_bytes())
        (self.root / "notes.txt").write_text("ignored")
        s = discovery.scan([str(self.root)])
        self.assertEqual((s["new"], s["duplicate"]), (1, 1))
        dup = ParserDocument.objects.get(original_filename="copy.pdf")
        self.assertEqual((dup.status, dup.relative_dir), (Status.DUPLICATE, "sub/deep"))
        self.assertEqual(discovery.scan([str(self.root)])["unchanged"], 2)
        pdfs.text_pdf(self.root / "a.pdf", ["different content " * 10])
        self.assertEqual(discovery.scan([str(self.root)])["changed"], 1)

    def test_original_never_modified(self):
        pdfs.text_pdf(self.root / "a.pdf", [pdfs.FACE, pdfs.ITEMS])
        before = discovery.sha256_file(str(self.root / "a.pdf"))
        self.run_one()
        self.assertEqual(before, discovery.sha256_file(str(self.root / "a.pdf")))


class ExtractionTests(Base):
    def test_text_page_uses_no_ocr(self):
        pdfs.text_pdf(self.root / "a.pdf", [pdfs.FACE])
        with mock.patch.object(extraction, "_ocr_image", side_effect=AssertionError("OCR must not run")):
            [p] = list(extraction.extract_pages(str(self.root / "a.pdf")))
        self.assertEqual((p.kind, p.engine), ("TEXT", "pymupdf"))
        self.assertIn("0310833996", p.text)

    def test_scanned_page_ocr(self):
        pdfs.scanned_pdf(self.root / "s.pdf", ["Authorisation No: 0310833996 Dated : 17.07.2019"])
        [p] = list(extraction.extract_pages(str(self.root / "s.pdf")))
        self.assertEqual((p.kind, p.engine), ("SCANNED", "tesseract"))
        self.assertIn("0310833996", p.text)

    def test_corrupted_and_encrypted_raise_unreadable(self):
        (self.root / "bad.pdf").write_bytes(b"%PDF-1.4 not really")
        pdfs.encrypted_pdf(self.root / "enc.pdf")
        for n in ("bad.pdf", "enc.pdf"):
            with self.assertRaises(extraction.PdfUnreadable):
                list(extraction.extract_pages(str(self.root / n)))


class PipelineTests(Base):
    def test_text_dfia_multipage_items_and_review_gate(self):
        pdfs.text_pdf(self.root / "a.pdf", [pdfs.FACE, pdfs.ITEMS])
        doc = self.run_one()
        self.assertEqual(doc.classification, "DFIA_TRANSFERABLE")
        self.assertEqual((doc.licence_number, str(doc.issue_date), doc.page_count), ("0310833996", "2019-07-17", 2))
        self.assertEqual(doc.items.count(), 3)
        self.assertEqual(doc.items.first().hs_code, "17011490")
        self.assertEqual(doc.items.first().source_page, 2)
        # expiry is not printed in readable form -> never invented, flagged, so a human must review
        self.assertIsNone(doc.expiry_date)
        self.assertEqual(doc.status, Status.REVIEW_REQUIRED)
        self.assertIn("expiry_date", [i["field"] for i in doc.validation_issues])

    def test_scanned_dfia_never_auto_completes(self):
        pdfs.scanned_pdf(self.root / "a.pdf", [pdfs.FACE])
        doc = self.run_one()
        self.assertEqual(doc.licence_number, "0310833996")
        self.assertEqual(doc.status, Status.REVIEW_REQUIRED)

    def test_filename_alone_is_not_evidence(self):
        pdfs.text_pdf(self.root / "DFIA 0310833996.pdf", ["Invoice for goods. Total 500 rupees. " * 5])
        doc = self.run_one("DFIA 0310833996.pdf")
        self.assertEqual((doc.classification, doc.status), ("NON_DFIA", Status.NON_DFIA))

    def test_letters_only_is_unknown_not_valid(self):
        pdfs.text_pdf(self.root / "a.pdf", ["Forwarding letter. Scheme: Duty Free Import Authorisation (DFIA)\nAuthorisation No: 0310833996 Dated : 17.07.2019"])
        doc = self.run_one()
        self.assertEqual((doc.classification, doc.status), ("UNKNOWN", Status.REVIEW_REQUIRED))

    def test_both_transferability_words_is_unknown(self):
        pdfs.text_pdf(self.root / "a.pdf", [pdfs.FACE + "\n(Non Transferable)", pdfs.ITEMS])
        self.assertEqual(self.run_one().classification, "UNKNOWN")

    def test_corrupted_does_not_crash_batch(self):
        (self.root / "bad.pdf").write_bytes(b"garbage")
        pdfs.text_pdf(self.root / "ok.pdf", [pdfs.FACE, pdfs.ITEMS])
        discovery.scan([str(self.root)])
        for d in ParserDocument.objects.all():
            pipeline.process(d.pk)
        self.assertEqual(ParserDocument.objects.get(original_filename="bad.pdf").status, Status.FAILED)
        self.assertEqual(ParserDocument.objects.get(original_filename="ok.pdf").status, Status.REVIEW_REQUIRED)

    def test_retry_after_failure(self):
        (self.root / "a.pdf").write_bytes(b"garbage")
        doc = self.run_one()
        self.assertEqual((doc.status, doc.attempts), (Status.FAILED, 1))
        pdfs.text_pdf(self.root / "a.pdf", [pdfs.FACE, pdfs.ITEMS])
        discovery.scan([str(self.root)])
        doc = ParserDocument.objects.get(pk=doc.pk); pipeline.process(doc.pk); doc.refresh_from_db()
        self.assertEqual((doc.status, doc.attempts), (Status.REVIEW_REQUIRED, 2))

    def test_lock_blocks_concurrent_processing(self):
        pdfs.text_pdf(self.root / "a.pdf", [pdfs.FACE])
        discovery.scan([str(self.root)])
        doc = ParserDocument.objects.get()
        first, tok = pipeline.acquire(doc.pk)
        self.assertIsNotNone(first)
        self.assertEqual(pipeline.process(doc.pk), "locked-or-duplicate")
        pipeline.release(first, tok)
        self.assertNotEqual(pipeline.process(doc.pk), "locked-or-duplicate")

    def test_pause(self):
        pdfs.text_pdf(self.root / "a.pdf", [pdfs.FACE])
        discovery.scan([str(self.root)])
        pipeline.set_paused(True); self.addCleanup(pipeline.set_paused, False)
        self.assertEqual(pipeline.process(ParserDocument.objects.get().pk), "paused")


class ValidationTests(TestCase):
    def ext(self, **fields):
        return {"fields": fields, "sources": {}, "candidates": {k: {v: [1]} for k, v in fields.items()}, "items": []}

    def codes(self, **fields):
        return {(i["code"], i["field"]) for i in validation.validate(self.ext(**fields), {})}

    def test_expiry_before_issue(self):
        self.assertIn(("expiry_before_issue", "expiry_date"), self.codes(licence_number="0310833996", issue_date="17.07.2019", expiry_date="01.01.2019"))

    def test_bad_date_and_number(self):
        c = self.codes(licence_number="12AB", issue_date="31.02.2019")
        self.assertIn(("bad_licence_number", "licence_number"), c)
        self.assertIn(("bad_date", "issue_date"), c)

    def test_conflicting_values_flagged_not_corrected(self):
        e = self.ext(licence_number="0310833996")
        e["candidates"]["licence_number"] = {"0310833996": [2], "0310833999": [1]}
        issues = validation.validate(e, {})
        self.assertTrue(any(i["code"] == "conflict" and i["severity"] == "error" for i in issues))
        self.assertEqual(e["fields"]["licence_number"], "0310833996")  # untouched

    def test_exporter_name_disagreement_is_flagged(self):
        e = self.ext(licence_number="0310833996")
        e["candidates"]["exporter_name"] = {"SSC Kms Impex": [1], "KIMS IMPEX": [5]}
        self.assertTrue(any(i["code"] == "conflict" and i["field"] == "exporter_name" for i in validation.validate(e, {})))

    def test_duplicate_licence_in_system(self):
        self.assertTrue(any(i["code"] == "duplicate_licence" for i in validation.validate(self.ext(licence_number="0310833996"), {}, {"0310833996"})))


class ApprovalTests(Base):
    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_user(username="rev", password="x") if get_user_model().USERNAME_FIELD == "username" else get_user_model().objects.create_user(email="r@x.com", password="x")

    def _doc(self):
        pdfs.text_pdf(self.root / "a.pdf", [pdfs.FACE, pdfs.ITEMS])
        doc = self.run_one()
        ParserDocument.objects.filter(pk=doc.pk).update(validation_issues=[i for i in doc.validation_issues if i["severity"] != "error"])
        return ParserDocument.objects.get(pk=doc.pk)

    def test_approve_creates_licence_and_items_once(self):
        doc = self._doc()
        lic = pipeline.approve_and_import(doc, self.user)
        self.assertEqual((lic.license_number, lic.import_license.count()), ("0310833996", 3))
        doc.refresh_from_db(); self.assertEqual((doc.status, doc.licence_id), (Status.IMPORTED, lic.pk))
        with self.assertRaises(pipeline.ImportBlocked):
            pipeline.approve_and_import(doc, self.user)

    def test_existing_licence_is_never_overwritten(self):
        LicenseDetailsModel.objects.create(license_number="0310833996", file_number="MANUAL")
        with self.assertRaises(pipeline.ImportBlocked):
            pipeline.approve_and_import(self._doc(), self.user)
        self.assertEqual(LicenseDetailsModel.objects.get(license_number="0310833996").file_number, "MANUAL")

    def test_uncertain_and_error_documents_cannot_be_approved(self):
        doc = self._doc()
        ParserDocument.objects.filter(pk=doc.pk).update(classification="UNKNOWN")
        with self.assertRaises(pipeline.ImportBlocked):
            pipeline.approve_and_import(ParserDocument.objects.get(pk=doc.pk), self.user)
        ParserDocument.objects.filter(pk=doc.pk).update(classification="DFIA_TRANSFERABLE", validation_issues=[{"severity": "error", "message": "x"}])
        with self.assertRaises(pipeline.ImportBlocked):
            pipeline.approve_and_import(ParserDocument.objects.get(pk=doc.pk), self.user)

    def test_import_rolls_back_on_failure(self):
        doc = self._doc()
        with mock.patch("apps.license.models.LicenseImportItemsModel.objects") as m:
            m.create.side_effect = RuntimeError("boom")
            with self.assertRaises(RuntimeError):
                pipeline.approve_and_import(doc, self.user)
        self.assertFalse(LicenseDetailsModel.objects.filter(license_number="0310833996").exists())
        self.assertEqual(ParserDocument.objects.get(pk=doc.pk).status, Status.REVIEW_REQUIRED)
