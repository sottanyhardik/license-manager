"""Register ingested documents (provenance + dedupe by (source, sha256)). Metadata only; never raises into an upload."""
from __future__ import annotations

import hashlib
import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.models import SourceDocument

logger = logging.getLogger(__name__)


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def register_document(content: bytes, *, source: str, kind: str, source_url: str = "", filename: str = "",
                      metadata: dict | None = None, fetched_at=None) -> tuple[SourceDocument, bool]:
    """→ (document, created). Idempotent: identical bytes from the same source return the existing row."""
    if not content:
        raise ValueError("Cannot register an empty document")
    digest = _sha256(content)
    existing = SourceDocument.objects.filter(source=source, sha256=digest).first()
    if existing:
        return existing, False
    try:
        with transaction.atomic():  # savepoint: a lost race must not poison the caller's transaction
            doc = SourceDocument.objects.create(
                source=source, kind=kind, sha256=digest, size=len(content), source_url=source_url,
                original_filename=filename[:255], metadata=metadata or {}, fetched_at=fetched_at or timezone.now())
        return doc, True
    except IntegrityError:
        return SourceDocument.objects.get(source=source, sha256=digest), False


def is_known(content: bytes, source: str) -> bool:
    return SourceDocument.objects.filter(source=source, sha256=_sha256(content)).exists()


def record_upload(upload, *, kind: str) -> SourceDocument | None:
    """Register an uploaded file; the file is rewound so the parser still reads it whole. Failures are logged, never raised."""
    try:
        upload.seek(0)
        content = upload.read()
        doc, _ = register_document(content, source=SourceDocument.UPLOAD, kind=kind, filename=getattr(upload, "name", "") or "")
        return doc
    except Exception:  # noqa: BLE001 - provenance must never break an upload
        logger.exception("SourceDocument registration failed")
        return None
    finally:
        try:
            upload.seek(0)
        except Exception:  # noqa: BLE001
            pass
