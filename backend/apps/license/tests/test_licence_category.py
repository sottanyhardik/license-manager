"""P2: licence category classifier — explicit markers only; anything unclear stays UNKNOWN."""
import pytest

from apps.license.parsers.licence_category import DFIA, MEIS, OTHER, SEIS, UNKNOWN, classify_licence_text

HEADER = "LICENCE/AUTHORISATION/SCRIP: (%s) / लाइसेंस\n"


@pytest.mark.parametrize("header,expected", [
    ("Transferable DFIA", DFIA),
    ("Non Transferable DFIA", DFIA),
    ("Transferable MEIS", MEIS),
    ("Transferable SEIS", SEIS),
    ("Duty Free Import Authorisation", DFIA),
    ("Merchandise Exports from India Scheme", MEIS),
    ("Service Exports from India Scheme", SEIS),
    ("Advance Authorisation", OTHER),
    ("EPCG Authorisation", OTHER),
])
def test_header_decides(header, expected):
    cat, evidence = classify_licence_text(HEADER % header + "body")
    assert cat == expected and evidence and evidence[0].startswith("header:")


def test_header_wins_over_body_mentions():
    text = HEADER % "Transferable DFIA" + "MEIS scrips may not be used. Advance Authorisation holders ..."
    assert classify_licence_text(text)[0] == DFIA


def test_unrecognised_header_is_unknown_not_assumed():
    assert classify_licence_text(HEADER % "Something New" + "body")[0] == UNKNOWN


def test_no_header_uses_body_markers_when_unambiguous():
    cat, ev = classify_licence_text("This is a Duty Free Import Authorisation issued ...")
    assert cat == DFIA and ev[0].startswith("text:")


def test_conflicting_body_markers_stay_unknown():
    cat, ev = classify_licence_text("DFIA and also MEIS and SEIS are mentioned")
    assert cat == UNKNOWN and any("conflict" in e for e in ev)


def test_no_markers_or_empty_is_unknown():
    assert classify_licence_text("random text")[0] == UNKNOWN
    assert classify_licence_text("")[0] == UNKNOWN and classify_licence_text(None)[0] == UNKNOWN


def test_other_only_when_no_primary_marker():
    assert classify_licence_text("An EPCG authorisation for capital goods")[0] == OTHER


def test_parse_result_carries_the_category(monkeypatch):
    from apps.license.parsers import dfia_pdf

    monkeypatch.setattr(dfia_pdf, "_full_text", lambda source: (HEADER % "Transferable DFIA" + "Authorisation Number 3011009264 Date 01/01/2026", "digital"))
    parsed = dfia_pdf.parse_dfia_pdf(b"x")
    assert parsed["licence_category"] == DFIA and parsed["category_evidence"][0].startswith("header:")
