"""Recursive PDF discovery with SHA-256 change/duplicate detection. Never touches the files."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from django.conf import settings
from django.db import transaction

from apps.dfia_parser.models import ParserDocument, ParserLog, Status


def sha256_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def iter_pdfs(root: str):
    for dirpath, _dirs, files in os.walk(root, followlinks=False):
        for name in sorted(files):
            if name.lower().endswith(".pdf"):
                yield Path(dirpath) / name


def _log(doc, message, level="INFO"):
    ParserLog.objects.create(document=doc, stage="DISCOVERY", level=level, message=message)


def scan(roots=None) -> dict:
    """Register every PDF under ``roots``. Returns counters. Safe to re-run."""
    roots = roots or settings.DFIA_PARSER_DIRS
    stats = {"new": 0, "changed": 0, "duplicate": 0, "unchanged": 0, "missing_root": 0}
    for root in roots:
        root = os.path.abspath(root)
        if not os.path.isdir(root):
            stats["missing_root"] += 1
            continue
        for pdf in iter_pdfs(root):
            _register(pdf, root, stats)
    return stats


@transaction.atomic
def _register(pdf: Path, root: str, stats: dict):
    path = str(pdf)
    digest = sha256_file(path)
    size = pdf.stat().st_size
    rel = os.path.relpath(pdf.parent, root)
    rel = "" if rel == "." else rel
    doc = ParserDocument.objects.filter(path=path).first()
    if doc and doc.sha256 == digest:
        stats["unchanged"] += 1
        return
    if doc:  # same path, new bytes: back to DISCOVERED so it is reprocessed; old items stay until then
        doc.sha256, doc.size_bytes, doc.status, doc.duplicate_of = digest, size, Status.DISCOVERED, None
        doc.status_detail = "file content changed"
        doc.save()
        _log(doc, f"content changed, new sha256 {digest[:12]}")
        stats["changed"] += 1
        return
    original = ParserDocument.objects.filter(sha256=digest).exclude(status=Status.DUPLICATE).order_by("id").first()
    doc = ParserDocument.objects.create(
        sha256=digest, path=path, original_filename=pdf.name, relative_dir=rel, size_bytes=size,
        status=Status.DUPLICATE if original else Status.DISCOVERED, duplicate_of=original,
        status_detail=f"identical bytes to {original.original_filename}" if original else "",
    )
    _log(doc, "duplicate of #%s" % original.pk if original else "discovered")
    stats["duplicate" if original else "new"] += 1
