"""Stage orchestration for one document: extract -> classify -> parse -> validate -> (human) import."""
from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.dfia_parser.models import Classification, ParserDocument, ParserImportItem, ParserLog, ParserPage, Status

from . import evidence, extraction, validation

LOCK_TTL = timedelta(minutes=30)
PAUSE_KEY = "dfia_parser:paused"
AUTO_COMPLETE_MIN_CONFIDENCE = 0.85
PROCESSABLE = (Status.DISCOVERED, Status.QUEUED, Status.FAILED, Status.REVIEW_REQUIRED, Status.COMPLETED, Status.NON_DFIA, Status.REJECTED)


def is_paused() -> bool:
    return bool(cache.get(PAUSE_KEY))


def set_paused(flag: bool):
    cache.set(PAUSE_KEY, flag, None) if flag else cache.delete(PAUSE_KEY)


def log(doc, stage, message, level="INFO", actor=""):
    ParserLog.objects.create(document=doc, stage=stage, level=level, message=message, actor=actor)


def _set(doc, status, detail=""):
    ParserDocument.objects.filter(pk=doc.pk).update(status=status, status_detail=detail)
    doc.status, doc.status_detail = status, detail


def acquire(doc_id: int) -> tuple[ParserDocument | None, str]:
    """Atomic claim so one file is never processed twice concurrently. Returns (doc, token)."""
    token, now = uuid.uuid4().hex, timezone.now()
    with transaction.atomic():
        doc = ParserDocument.objects.select_for_update().get(pk=doc_id)
        if doc.status == Status.DUPLICATE or (doc.locked_at and now - doc.locked_at < LOCK_TTL):
            return None, ""
        doc.locked_at, doc.lock_token, doc.attempts = now, token, doc.attempts + 1
        doc.save(update_fields=["locked_at", "lock_token", "attempts"])
    return doc, token


def release(doc: ParserDocument, token: str):
    ParserDocument.objects.filter(pk=doc.pk, lock_token=token).update(locked_at=None, lock_token="")


def process(doc_id: int) -> str:
    """Run all stages. Never raises for bad input: failures are recorded on the document."""
    if is_paused():
        return "paused"
    doc, token = acquire(doc_id)
    if not doc:
        return "locked-or-duplicate"
    try:
        _run(doc)
    except extraction.PdfUnreadable as exc:
        _set(doc, Status.FAILED, str(exc)); log(doc, "EXTRACT", str(exc), "ERROR")
    except FileNotFoundError:
        _set(doc, Status.FAILED, "file missing on disk"); log(doc, "EXTRACT", "file missing on disk", "ERROR")
    except Exception as exc:  # one bad PDF must not stop the batch; traceback detail goes to the log
        _set(doc, Status.FAILED, f"{type(exc).__name__}: {exc}"); log(doc, "PIPELINE", f"{type(exc).__name__}: {exc}", "ERROR")
    finally:
        release(doc, token)
    return doc.status


def _run(doc: ParserDocument):
    _set(doc, Status.EXTRACTING)
    log(doc, "EXTRACT", f"attempt {doc.attempts}, parser v{evidence.PARSER_VERSION}")
    results = list(extraction.extract_pages(doc.path))
    with transaction.atomic():
        doc.pages.all().delete()
        doc.items.all().delete()
        ParserPage.objects.bulk_create(ParserPage(
            document=doc, number=r.number, kind=r.kind, engine=r.engine, text=r.text,
            ocr_confidence=r.ocr_confidence, has_tables=bool(r.tables), tables=r.tables) for r in results)
    pages = [{"number": r.number, "text": r.text, "ocr_confidence": r.ocr_confidence} for r in results]
    ocr_pages = sum(r.engine == "tesseract" for r in results)
    log(doc, "EXTRACT", f"{len(results)} pages, {ocr_pages} OCR'd")

    _set(doc, Status.CLASSIFYING)
    cls = evidence.classify(pages)
    doc.page_count, doc.classification = len(results), cls["classification"]
    doc.classification_confidence = cls["confidence"]
    doc.classification_evidence = {"reasons": cls["reasons"], "pages": cls["pages"]}
    log(doc, "CLASSIFY", f"{cls['classification']} ({cls['confidence']}): {'; '.join(cls['reasons'])}")
    if cls["classification"] == Classification.NON_DFIA:
        doc.processed_at, doc.parser_version = timezone.now(), evidence.PARSER_VERSION
        doc.save()
        _set(doc, Status.NON_DFIA, cls["reasons"][0])
        return

    _set(doc, Status.PARSING)
    ext = evidence.extract_fields(pages)
    f = ext["fields"]
    from apps.license.models import LicenseDetailsModel
    existing = set(LicenseDetailsModel.objects.filter(license_number=f.get("licence_number", "")).values_list("license_number", flat=True))

    _set(doc, Status.VALIDATING)
    issues = validation.validate(ext, {p["number"]: p["text"] for p in pages}, existing)
    doc.licence_number = f.get("licence_number", "")
    doc.exporter_name = (f.get("exporter_name") or "")[:300]
    doc.issue_date, doc.expiry_date = evidence.to_date(f.get("issue_date")), evidence.to_date(f.get("expiry_date"))
    doc.parsed_data = {**f, "candidates": ext["candidates"]}
    doc.field_sources, doc.validation_issues = ext["sources"], issues
    mean_ocr = [r.ocr_confidence for r in results if r.ocr_confidence is not None]
    quality = (sum(mean_ocr) / len(mean_ocr) / 100) if mean_ocr else 1.0
    present = sum(bool(f.get(k)) for k in validation.MANDATORY) / len(validation.MANDATORY)
    doc.extraction_confidence = round(present * quality, 2)
    doc.parser_version, doc.processed_at = evidence.PARSER_VERSION, timezone.now()
    doc.save()
    ParserImportItem.objects.bulk_create(ParserImportItem(
        document=doc, serial_number=i["serial_number"], description=i["description"], hs_code=i["hs_code"],
        quantity=i["quantity"], unit=i["unit"], source_page=i["source_page"], raw=i) for i in ext["items"])
    for i in issues:
        log(doc, "VALIDATE", f"{i['severity']} {i['code']}: {i['message']}", "WARN" if i["severity"] == "warning" else "ERROR")

    # Only clean, confidently-classified DFIAs skip manual review; OCR'd or uncertain results never do.
    clean = (not issues and doc.classification in (Classification.DFIA_TRANSFERABLE, Classification.DFIA_NON_TRANSFERABLE)
             and (doc.classification_confidence or 0) >= AUTO_COMPLETE_MIN_CONFIDENCE and not ocr_pages)
    _set(doc, Status.COMPLETED if clean else Status.REVIEW_REQUIRED, "" if clean else f"{len(issues)} issue(s); classification {doc.classification}")


# ---------------------------------------------------------------- human decisions

class ImportBlocked(Exception):
    pass


def reject(doc: ParserDocument, user, reason: str = ""):
    ParserDocument.objects.filter(pk=doc.pk).update(status=Status.REJECTED, status_detail=reason, reviewed_by=user, reviewed_at=timezone.now())
    log(doc, "REVIEW", f"rejected: {reason}", actor=getattr(user, "username", ""))


def _dec(value, places):
    try:
        return Decimal(value).quantize(Decimal(1).scaleb(-places))
    except (InvalidOperation, TypeError):
        return Decimal(0).quantize(Decimal(1).scaleb(-places))


@transaction.atomic
def approve_and_import(doc: ParserDocument, user) -> "LicenseDetailsModel":  # noqa: F821
    """Human approval. Creates the licence in the existing tables; never overwrites an existing one."""
    from apps.core.models import HSCodeModel
    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel

    doc = ParserDocument.objects.select_for_update().get(pk=doc.pk)
    if doc.status not in (Status.REVIEW_REQUIRED, Status.COMPLETED):
        raise ImportBlocked(f"status {doc.status} cannot be approved")
    if doc.classification not in (Classification.DFIA_TRANSFERABLE, Classification.DFIA_NON_TRANSFERABLE):
        raise ImportBlocked(f"classification {doc.classification or 'unset'} is not a valid DFIA")
    errors = [i for i in doc.validation_issues if i["severity"] == "error"]
    if errors:
        raise ImportBlocked("blocking validation errors: " + "; ".join(i["message"] for i in errors))
    if LicenseDetailsModel.objects.filter(license_number=doc.licence_number).exists():
        raise ImportBlocked(f"licence {doc.licence_number} already exists")

    lic = LicenseDetailsModel.objects.create(
        license_number=doc.licence_number, license_date=doc.issue_date, license_expiry_date=doc.expiry_date,
        file_number=doc.parsed_data.get("file_number"), archived_exporter_name=doc.exporter_name, created_by=user)
    for n, it in enumerate(doc.items.all(), 1):
        LicenseImportItemsModel.objects.create(
            license=lic, serial_number=int(it.serial_number) if it.serial_number.isdigit() else n,
            hs_code=HSCodeModel.objects.filter(hs_code=it.hs_code).first(),  # never auto-create master data
            description=it.description, quantity=_dec(it.quantity, 3))
    doc.licence, doc.status, doc.reviewed_by, doc.reviewed_at = lic, Status.IMPORTED, user, timezone.now()
    doc.save(update_fields=["licence", "status", "reviewed_by", "reviewed_at"])
    log(doc, "IMPORT", f"created licence #{lic.pk}", actor=getattr(user, "username", ""))
    return lic
