"""Code defaults for the Item Pivot classification rules.

These seed ``PivotCategoryRule`` (migration 0058) and are the fallback while that
table is empty. E5 and C969 are converted mechanically from their code tables;
A3627 is the ordered rule list that used to be if-statements in a3627_classifier.
Imports of the legacy tables are lazy: product_classification imports the engine.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

CONFIRMED, AMBIGUOUS = "CONFIRMED", "AMBIGUOUS"
FIRST, UNIQUE = "FIRST", "UNIQUE"


@dataclass(frozen=True)
class RuleRow:
    category: str
    condition: dict
    norm_scope: str = ""
    stage: int = 0
    priority: int = 100
    outcome: str = CONFIRMED
    resolution: str = FIRST
    key: str = ""
    reason: str = ""
    multi_signals: tuple = ()
    sort_order: int = 99


# ---- condition builders -------------------------------------------------------------
def AND(*c): return {"operator": "AND", "conditions": list(c)}
def OR(*c): return {"operator": "OR", "conditions": list(c)}
def NOT(c): return {"operator": "NOT", "conditions": [c]}
def _leaf(op, *v): return {"op": op, "value": list(v)}
def HSN(*p): return _leaf("hsn_prefix", *p)
def HSN_EQ(*p): return _leaf("hsn_equals", *p)
def TEXT(*p): return _leaf("text_any", *p)
def TEXT_WORD(*p): return _leaf("text_word", *p)
def PHRASE(*p): return _leaf("phrase_any", *p)
def PHRASE_WORD(*p): return _leaf("phrase_word", *p)
def PHRASE_RE(*p): return _leaf("phrase_regex", *p)
def NAME_RE(*p): return _leaf("name_regex", *p)
def NAME_RE_START(*p): return _leaf("name_regex_start", *p)
def NAME_EQ(*p): return _leaf("name_equals", *p)
def NORM_EQ(*p): return _leaf("norm_equals", *p)
ALWAYS = {"op": "always"}


# ---- E5 / generic ---------------------------------------------------------------------
def _e5_condition(c: dict) -> dict | None:
    """Same decision table as the old classify_product loop."""
    parts = []
    excludes = []
    if c.get("exclude_hsn_prefixes"):
        excludes.append(HSN(*c["exclude_hsn_prefixes"]))
    if c.get("exclude_desc_contains"):
        excludes.append(TEXT(*c["exclude_desc_contains"]))
    if c.get("norm"):
        parts.append(NORM_EQ(c["norm"]))
    if not c.get("hsn_prefixes") and not c.get("desc_contains_any"):
        if not c.get("desc_contains_all"):
            return None  # never matched in the old loop either
        parts += [TEXT(k) for k in c["desc_contains_all"]]
    else:
        any_of = []
        if c.get("hsn_prefixes"):
            any_of.append(HSN(*c["hsn_prefixes"]))
        if c.get("desc_contains_any"):
            any_of.append(TEXT(*c["desc_contains_any"]))
        if c.get("desc_word_any"):
            any_of.append(TEXT_WORD(*c["desc_word_any"]))
        parts.append(OR(*any_of))
        parts += [TEXT(k) for k in c.get("desc_contains_all", [])]
        if c.get("desc_required_any"):
            parts.append(TEXT(*c["desc_required_any"]))
    parts += [NOT(e) for e in excludes]
    return AND(*parts)


def _e5_rows() -> list[RuleRow]:
    from apps.license.services.product_classification import E5_PRODUCT_CONDITIONS

    rows = []
    for index, c in enumerate(E5_PRODUCT_CONDITIONS):
        condition = _e5_condition(c)
        if condition is not None:
            rows.append(RuleRow(c["name"], condition, priority=(index + 1) * 10, key=f"E5.{c['name']}",
                                sort_order=c.get("sort_order", 99)))
    return rows


# ---- C969 -----------------------------------------------------------------------------
def _c969_rows() -> list[RuleRow]:
    from apps.license.services.c969_product_classifier import (
        C969_GENERIC_CATEGORIES, C969_NORM, C969_PRODUCT_NAME_MAPPINGS, NO_DESCRIPTION, UNRECOGNISED,
    )

    rows, n = [], C969_NORM
    for i, m in enumerate(C969_PRODUCT_NAME_MAPPINGS):
        parts = [NAME_RE(p) for p in m.requires] + [NOT(NAME_RE(p)) for p in m.excludes]
        rows.append(RuleRow(m.classifier, AND(*parts), n, 0, (i + 1) * 10, resolution=UNIQUE,
                            key=f"C969.NAME.{m.product_name}", reason="product name (must match exactly one product)"))
    rows.append(RuleRow(NO_DESCRIPTION, NAME_EQ("", "DELETED"), n, 1, 10, key="C969.NO_DESCRIPTION",
                        reason="blank or deleted description"))
    for i, (name, alternatives) in enumerate(C969_GENERIC_CATEGORIES):
        rows.append(RuleRow(name, OR(*[AND(*[NAME_RE_START(p) for p in alt]) for alt in alternatives]),
                            n, 2, (i + 1) * 10, key=f"C969.GENERIC.{name}", reason="generic C969 product"))
    rows.append(RuleRow(UNRECOGNISED, ALWAYS, n, 3, 10, key="C969.UNRECOGNISED", reason="names no known product"))
    return rows


# ---- A3627 ----------------------------------------------------------------------------
def _a3627_rows() -> list[RuleRow]:
    n = "A3627"
    other_than_rutile = PHRASE("other than rutile")
    glass_formers = PHRASE("glass former")
    soda_ash = PHRASE("soda ash")
    tio2 = PHRASE_RE(r"\btit\w*ium dioxide\b")
    rutile = PHRASE("rutile")
    composite = PHRASE("modifiers namely", "intermediates namely", "other special additives",
                       "glass formers namely", "packing material")
    oxides = PHRASE("aluminium oxide", "aluminum oxide", "zinc oxide", "zirconium oxide")
    not_oxide_rutile_guard = [NOT(other_than_rutile), NOT(soda_ash)]

    # Sr. 22 sub-product signals: more than one true flags the line as multi-product.
    sr22 = (
        OR(PHRASE("pp laminated"), AND(PHRASE_WORD("laminated"), PHRASE_WORD("pp"))),
        PHRASE("bb board"),
        PHRASE("kraft liner"),
        OR(HSN("4415"), PHRASE("wooden", "pallet")),
        AND(PHRASE_WORD("pp"), NOT(HSN("48"))),
    )

    def r(category, condition, key, reason, **kw):
        return RuleRow(category, condition, n, 0, 0, key=key, reason=reason, **kw)

    rules = [
        r("TITANIUM DIOXIDE", OR(AND(tio2, PHRASE("other than")), AND(HSN("3206"), other_than_rutile)),
          "A3627.SR17.TITANIUM_DIOXIDE", "titanium dioxide other than rutile"),
        r("TITANIUM DIOXIDE", AND(PHRASE("other special additives", "nucleating agents"), OR(tio2, HSN("32061110"))),
          "A3627.SR17.TITANIUM_DIOXIDE_COMPOSITE", "Sr. 17 special additives list"),
        r("RUTILE", AND(*not_oxide_rutile_guard, glass_formers, OR(HSN("32061190", "32061110", "28110000"), rutile)),
          "A3627.SR01.RUTILE_GLASS_FORMERS", "glass formers list (Sr. 1)"),
        r("RUTILE", AND(*not_oxide_rutile_guard, HSN("3206"), rutile),
          "A3627.SR01.RUTILE_HSN_3206", "HSN 3206 with RUTILE"),
        r("", AND(HSN("32061190", "32061110"), NOT(glass_formers), NOT(rutile), NOT(tio2), NOT(composite)),
          "A3627.SR01.RUTILE_HSN_ONLY", "rutile HSN without description", outcome=AMBIGUOUS),
        r("ALUMINIUM OXIDE", AND(oxides, rutile), "A3627.SR06.ALUMINIUM_OXIDE", "oxide list also names RUTILE",
          outcome=AMBIGUOUS),
        r("ALUMINIUM OXIDE", oxides, "A3627.SR06.ALUMINIUM_OXIDE", "Sr. 6 oxide list"),
        r("", HSN_EQ("28182000", "28170010", "28256010"), "A3627.SR06.ALUMINIUM_OXIDE_HSN_ONLY",
          "Sr. 6 HSN without description", outcome=AMBIGUOUS),
        r("SODA ASH", OR(HSN_EQ("28362010"), soda_ash, AND(PHRASE("modifiers namely"), PHRASE("soda"))),
          "A3627.SR11.SODA_ASH", "Sr. 11 soda ash"),
        r("ALUMINIUM FOIL", OR(HSN("7607"), PHRASE("7607")), "A3627.ALUMINIUM_FOIL_7607", "HSN or description 7607"),
        r("SILICA", AND(HSN("28110000"), PHRASE("silica"), OR(NOT(PHRASE("fumed silica")), PHRASE("other than fumed silica"))),
          "A3627.GLASS_FORMER.SILICA", "silica other than fumed"),
        r("BORAX", OR(HSN("28401900"), PHRASE("borax")), "A3627.GLASS_FORMER.BORAX", "borax"),
    ]
    for hsn, category in (("39021000", "PP"), ("48070030", "BB-BOARD"), ("48115900", "PP LAMINATED BOARD"),
                          ("48041100", "KRAFT LINER")):
        rules.append(r(category, HSN_EQ(hsn), f"A3627.SR22.HSN.{hsn}", "declared HSN", multi_signals=sr22))
    rules.append(r("WOODEN SHEETS / PALLETS", HSN("4415"), "A3627.SR22.HSN.{hsn}", "declared HSN", multi_signals=sr22))
    for category, condition, key in (
        ("PP LAMINATED BOARD", sr22[0], "PP_LAMINATED_BOARD"),
        ("BB-BOARD", sr22[1], "BB_BOARD"),
        ("KRAFT LINER", sr22[2], "KRAFT_LINER"),
        ("WOODEN SHEETS / PALLETS", sr22[3], "WOODEN_SHEETS_PALLETS"),
        ("PP", sr22[4], "PP"),
    ):
        rules.append(r(category, condition, f"A3627.SR22.DESC.{key}", "description"))
    return [RuleRow(**{**x.__dict__, "priority": (i + 1) * 10}) for i, x in enumerate(rules)]


@lru_cache(maxsize=1)
def default_rules() -> tuple[RuleRow, ...]:
    return tuple(_a3627_rows() + _c969_rows() + _e5_rows())


@lru_cache(maxsize=1)
def default_column_order() -> tuple[tuple[str, int, tuple[str, ...]], ...]:
    """(norm, block position, leading categories) from the legacy per-norm display sequences."""
    from apps.license.services.product_classification import NORM_DISPLAY_SEQUENCES

    return tuple((norm, (i + 1) * 10, tuple(seq)) for i, (norm, seq) in enumerate(NORM_DISPLAY_SEQUENCES.items()))
