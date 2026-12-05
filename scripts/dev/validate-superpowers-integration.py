#!/usr/bin/env python3
"""Validate the License Manager Superpowers integration.

This script intentionally uses only the Python standard library. It checks the
project skill catalog, the pinned upstream reference snapshot, and local docs
that describe installation and compatibility.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / ".claude" / "skills"
UPSTREAM = ROOT / ".claude" / "reference" / "superpowers"
DOCS = ROOT / "docs" / "engineering"
EXPECTED_UPSTREAM_COMMIT = "22f0b463e7a5e579904dd6211a520321035526f7"
REQUIRED_SECTIONS = [
    "## Purpose",
    "## When to invoke",
    "## Mandatory inspection steps",
    "## Execution workflow",
    "## Safety rules",
    "## Expected output",
    "## Related skills",
    "## Verification requirements",
]
REQUIRED_DOCS = [
    "SUPERPOWERS_AUDIT.md",
    "SUPERPOWERS_COMPATIBILITY.md",
    "SUPERPOWERS_IMPLEMENTATION.md",
    "SUPERPOWERS_SKILLS_CATALOG.md",
    "SUPERPOWERS_AGENT_WORKFLOW.md",
]
DOMAIN_SKILLS = {
    "allotment-planning",
    "boe-reconciliation",
    "canonical-item-mapping",
    "cif-balance-auditor",
    "dfia-business-rules",
    "license-reporting-auditor",
}
PROTECTED_TERMS = ["owner", "CIF", "DFIA"]


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        fail(f"{path} is missing YAML frontmatter")
    end = text.find("\n---", 4)
    if end == -1:
        fail(f"{path} has unterminated YAML frontmatter")
    metadata: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if ":" in line and not line.startswith(" "):
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip().strip('"')
    return metadata


def validate_project_skills() -> tuple[int, int]:
    skill_files = sorted(SKILLS.glob("*/SKILL.md"))
    if not skill_files:
        fail("no project skills found")

    names: dict[str, Path] = {}
    integration_count = 0
    for skill in skill_files:
        metadata = parse_frontmatter(skill)
        name = metadata.get("name") or skill.parent.name
        description = metadata.get("description", "")
        if not description:
            fail(f"{skill} is missing a description")
        if name in names:
            fail(f"duplicate skill name {name!r}: {names[name]} and {skill}")
        names[name] = skill

        text = skill.read_text(encoding="utf-8")
        if "superpowers_integration: true" in text:
            integration_count += 1
            missing = [section for section in REQUIRED_SECTIONS if section not in text]
            if missing:
                fail(f"{skill} is missing required sections: {', '.join(missing)}")
            if name in DOMAIN_SKILLS:
                missing_terms = [term for term in PROTECTED_TERMS if term not in text]
                if missing_terms:
                    fail(f"{skill} is missing domain safety terms: {', '.join(missing_terms)}")

    if integration_count != 25:
        fail(f"expected 25 Superpowers integration skills, found {integration_count}")
    return len(skill_files), integration_count


def validate_upstream_reference() -> int:
    version = UPSTREAM / "UPSTREAM_VERSION.md"
    license_file = UPSTREAM / "LICENSE"
    if not version.exists():
        fail("missing upstream provenance file")
    if not license_file.exists():
        fail("missing upstream LICENSE")
    if EXPECTED_UPSTREAM_COMMIT not in version.read_text(encoding="utf-8"):
        fail("upstream provenance file does not record expected commit")
    skill_files = sorted((UPSTREAM / "skills").glob("*/SKILL.md"))
    if len(skill_files) != 15:
        fail(f"expected 15 upstream reference skills, found {len(skill_files)}")
    for skill in skill_files:
        parse_frontmatter(skill)
    return len(skill_files)


def validate_docs() -> int:
    missing = [doc for doc in REQUIRED_DOCS if not (DOCS / doc).exists()]
    if missing:
        fail(f"missing Superpowers docs: {', '.join(missing)}")
    combined = "\n".join((DOCS / doc).read_text(encoding="utf-8") for doc in REQUIRED_DOCS).lower()
    for term in ["pending", "verified", "not executed"]:
        if term not in combined:
            fail(f"Superpowers docs should distinguish verification status and include {term!r}")
    return len(REQUIRED_DOCS)


def validate_local_references() -> int:
    checked = 0
    pattern = re.compile(r"`((?:\.claude|docs|scripts)/[^`\n]+)`")
    integration_skills = [
        path for path in sorted(SKILLS.glob("*/SKILL.md"))
        if "superpowers_integration: true" in path.read_text(encoding="utf-8")
    ]
    for path in integration_skills + sorted(DOCS.glob("SUPERPOWERS*.md")):
        text = path.read_text(encoding="utf-8")
        for match in pattern.finditer(text):
            candidate = match.group(1).rstrip(".,")
            if "[" in candidate or "|" in candidate or "*" in candidate or "{" in candidate:
                continue
            checked += 1
            if not (ROOT / candidate).exists():
                fail(f"{path} references missing path {candidate}")
    return checked


def main() -> int:
    total_skills, integration_count = validate_project_skills()
    upstream_count = validate_upstream_reference()
    doc_count = validate_docs()
    reference_count = validate_local_references()
    print("Superpowers integration validation passed")
    print(f"Project skills: {total_skills}")
    print(f"Superpowers integration skills: {integration_count}")
    print(f"Upstream reference skills: {upstream_count}")
    print(f"Documentation files checked: {doc_count}")
    print(f"Local references checked: {reference_count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
