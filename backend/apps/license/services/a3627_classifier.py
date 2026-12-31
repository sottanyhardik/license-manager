"""Authoritative classification registry for SION norm A3627 (glass & ceramic).

One place defines the A3627 products. ``product_classification.classify_product``
delegates here for norm A3627, and the item pivot (JSON and Excel) reads the
result from there.

Serial numbers are deliberately NOT a classification gate. The same Sr. No.
carries different products across licenses (Sr. No. 6 holds 50+ "PACKING
MATERIAL / WOODEN PALLETS" lines), so the description and HSN decide. The serial
is accepted and returned for diagnostics only.

Rules are evaluated in order; the first rule that matches decides. A line that
matches a rule but carries a contradiction (for example Sr. No. 6 oxide wording
together with "RUTILE") is returned as AMBIGUOUS and is not classified.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

CONFIRMED = "CONFIRMED"
AMBIGUOUS = "AMBIGUOUS"
UNMATCHED = "UNMATCHED"

NORM = "A3627"

# Canonical display labels. Every consumer (API, pivot JSON, Excel, frontend keys) uses these.
RUTILE = "RUTILE"
ALUMINIUM_OXIDE = "ALUMINIUM OXIDE"
SODA_ASH = "SODA ASH"
TITANIUM_DIOXIDE = "TITANIUM DIOXIDE"
PP = "PP"
BB_BOARD = "BB-BOARD"
PP_LAMINATED_BOARD = "PP LAMINATED BOARD"
KRAFT_LINER = "KRAFT LINER"
WOODEN_SHEETS_PALLETS = "WOODEN SHEETS / PALLETS"
ALUMINIUM_FOIL = "ALUMINIUM FOIL"
SILICA = "SILICA"
BORAX = "BORAX"

# Tolerates the "TITRANIUM" spelling seen in the real Sr. No. 17 records.
TITANIUM_DIOXIDE_PATTERN = re.compile(r"\btit\w*ium dioxide\b")

# Declared HSN of each Sr. No. 22 product. A line's own HSN decides before its description.
SR22_HSN_CATEGORY = {
    "39021000": PP,
    "48070030": BB_BOARD,
    "48115900": PP_LAMINATED_BOARD,
    "48041100": KRAFT_LINER,
}


@dataclass(frozen=True)
class A3627Classification:
    category: Optional[str]
    rule_id: str
    status: str
    reason: str
    multi_product: bool = False


def normalize_hsn(hs_code: str | None) -> str:
    """Digits only, leading zeroes kept: '3206.11.10' -> '32061110'."""
    return re.sub(r"\D", "", hs_code or "")


def normalize_description(description: str | None) -> str:
    """Lower-case, punctuation and hyphens become spaces, whitespace collapsed.

    'BB-Board 2/S Glazed' and 'bb board 2 s glazed' compare equal.
    """
    text = re.sub(r"[^a-z0-9%]+", " ", (description or "").lower())
    return " ".join(text.split())


def _has_any(desc: str, phrases: tuple[str, ...]) -> bool:
    return any(phrase in desc for phrase in phrases)


def _has_word(desc: str, word: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", desc) is not None


def classify_a3627(serial_no: int | None, hs_code: str | None, description: str | None) -> A3627Classification:
    """Return the A3627 product for one import line.

    The rules live in ``PivotCategoryRule`` (scope A3627), seeded from
    ``pivot_rule_defaults``. ``serial_no`` is accepted for diagnostics and never changes the outcome.
    """
    from apps.license.services.pivot_rule_engine import classify_scope

    match = classify_scope(NORM, hs_code, description)
    if match.status == UNMATCHED:
        return A3627Classification(None, "A3627.UNMATCHED", UNMATCHED, "no A3627 rule")
    return A3627Classification(match.category, match.rule_key, match.status, match.reason, match.multi_product)


def registry_version() -> str:
    """Fingerprint of the classification code. Changes whenever a rule or label changes.

    Report cache keys include it, so a cached pivot cannot outlive the rules that built it.
    """
    services = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    from apps.license.services.pivot_rule_engine import rules_fingerprint

    for name in ("a3627_classifier.py", "product_classification.py", "pivot_rule_defaults.py", "pivot_rule_engine.py"):
        digest.update((services / name).read_bytes())
    digest.update(rules_fingerprint().encode())
    return digest.hexdigest()[:16]
