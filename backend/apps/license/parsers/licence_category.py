"""Classify a DGFT licence document as DFIA / MEIS / SEIS / OTHER / UNKNOWN from its text.

Only explicit markers decide. The licence header line (``LICENCE/AUTHORISATION/SCRIP: (<type>)``) wins over body text;
ambiguous or missing evidence stays UNKNOWN — a category is never assumed.
"""
from __future__ import annotations

import re

DFIA, MEIS, SEIS, OTHER, UNKNOWN = "DFIA", "MEIS", "SEIS", "OTHER", "UNKNOWN"

_PRIMARY = {
    DFIA: re.compile(r"\bdfia\b|duty\s+free\s+import\s+authori[sz]ation", re.I),
    MEIS: re.compile(r"\bmeis\b|merchandise\s+exports?\s+from\s+india\s+scheme", re.I),
    SEIS: re.compile(r"\bseis\b|service\s+exports?\s+from\s+india\s+scheme", re.I),
}
_OTHER = re.compile(r"advance\s+authori[sz]ation|\bepcg\b|export\s+promotion\s+capital\s+goods|\brodtep\b|\brosctl\b|duty\s+drawback", re.I)
_HEADER = re.compile(r"LICENCE\s*/\s*AUTHORISATION\s*/\s*SCRIP\s*:\s*\(([^)]{1,80})\)", re.I)


def _markers(text: str) -> list[str]:
    return [cat for cat, rx in _PRIMARY.items() if rx.search(text)]


def classify_licence_text(text: str | None) -> tuple[str, list[str]]:
    """→ (category, evidence). Evidence strings start with ``header:`` or ``text:``."""
    if not text or not text.strip():
        return UNKNOWN, ["no text"]
    if m := _HEADER.search(text):
        label = " ".join(m.group(1).split())
        found = _markers(label)
        if len(found) == 1:
            return found[0], [f"header: {label}"]
        if not found and _OTHER.search(label):
            return OTHER, [f"header: {label}"]
        return UNKNOWN, [f"header: {label} (not a recognised scheme)" if not found else f"header: {label} (conflict {','.join(found)})"]
    found = _markers(text)
    if len(found) == 1:
        return found[0], [f"text: {_PRIMARY[found[0]].search(text).group(0)}"]
    if len(found) > 1:
        return UNKNOWN, [f"text: conflict {','.join(found)}"]
    if m := _OTHER.search(text):
        return OTHER, [f"text: {m.group(0)}"]
    return UNKNOWN, ["no scheme marker"]
