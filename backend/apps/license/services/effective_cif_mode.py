"""Canonical selection of the CIF balance source for a licence import row.

The legacy branch intentionally delegates to its caller's already-established
calculation.  Keeping it as a selector (rather than recreating that formula)
guarantees that NULL and False cannot drift from legacy behaviour.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable


LEGACY = "LICENSE"
INDIVIDUAL_ITEM = "INDIVIDUAL_ITEM"


def has_adjacent_cif_rows(rows) -> bool:
    """True when two consecutive import rows (by serial) both carry a CIF.

    ``rows`` is an iterable of ``(serial_number, has_cif)``.  Duplicate serials
    (an import list that was built more than once) are collapsed first.

    A licence-level licence has its CIF on the FIRST row of the list only; when
    the list is built several times that "CIF row followed by empty rows" block
    repeats (e.g. rows 1, 41, 81), so CIF appears more than once but never on
    neighbouring rows.  Real per-item CIF puts a value on consecutive rows.
    """
    by_serial = {}
    for serial, has_cif in rows:
        by_serial[serial] = by_serial.get(serial, False) or bool(has_cif)
    ordered = [by_serial[k] for k in sorted(by_serial, key=lambda v: (v is None, v))]
    return any(a and b for a, b in zip(ordered, ordered[1:]))


def licence_uses_individual_cif(licence) -> bool:
    """Whether import-item CIF values are authoritative for this licence.

    Explicit True/False on ``individual_item_cif_override`` always wins.  With
    no override (NULL) the licence is individual only when CIF sits on
    consecutive import rows (see :func:`has_adjacent_cif_rows`).
    """
    override = getattr(licence, "individual_item_cif_override", None)
    if override is True or override is False:
        return override
    pk = getattr(licence, "pk", None)
    if pk is None:
        return False
    cached = getattr(licence, "_auto_individual_cif", None)
    if cached is None:
        from apps.license.models import LicenseImportItemsModel
        rows = LicenseImportItemsModel.objects.filter(license_id=pk).values_list("serial_number", "cif_fc")
        cached = has_adjacent_cif_rows((sn, (cif or 0) > 0) for sn, cif in rows)
        try:
            licence._auto_individual_cif = cached
        except AttributeError:
            pass
    return cached


def individual_licence_ids(license_ids) -> set:
    """Batched :func:`licence_uses_individual_cif` for many licences."""
    ids = list({i for i in license_ids if i})
    if not ids:
        return set()
    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel
    overrides = dict(LicenseDetailsModel.objects.filter(pk__in=ids).values_list("pk", "individual_item_cif_override"))
    result = {pk for pk, o in overrides.items() if o is True}
    auto_ids = [pk for pk, o in overrides.items() if o is None]
    if auto_ids:
        per_licence = {}
        for lid, sn, cif in LicenseImportItemsModel.objects.filter(license_id__in=auto_ids).values_list("license_id", "serial_number", "cif_fc"):
            per_licence.setdefault(lid, []).append((sn, (cif or 0) > 0))
        result |= {lid for lid, rows in per_licence.items() if has_adjacent_cif_rows(rows)}
    return result


def resolve_effective_cif_mode(licence) -> str:
    """INDIVIDUAL_ITEM when the licence uses per-item CIF (override or auto-detected)."""
    return INDIVIDUAL_ITEM if licence_uses_individual_cif(licence) else LEGACY


def _decimal(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value or 0))


@dataclass(frozen=True)
class EffectiveCifProjection:
    """Auditable item CIF projection shared by read and mutation consumers.

    ``legacy_row_balance`` remains available for audit, while the false/null
    branch displays the licence-wide CIF balance.
    """

    raw_override: bool | None
    effective_mode: str
    legacy_row_balance: Decimal
    individual_item_balance: Decimal
    license_balance_cif: Decimal
    effective_row_balance: Decimal
    balance_source: str
    footer_totals: dict[str, Decimal]
    diagnostics: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "raw_override": self.raw_override,
            "effective_mode": self.effective_mode,
            "legacy_row_balance": self.legacy_row_balance,
            "individual_item_balance": self.individual_item_balance,
            "license_balance_cif": self.license_balance_cif,
            "effective_row_balance": self.effective_row_balance,
            "balance_source": self.balance_source,
            "footer_totals": self.footer_totals,
            "diagnostics": self.diagnostics,
        }


def project_effective_item_cif(
    *, licence, item, legacy_row_balance: Decimal | Any | Callable[[], Any],
    individual_item_balance: Decimal | None = None, effective_mode: str | None = None,
) -> EffectiveCifProjection:
    """Project an item's effective CIF balance without duplicating formulas.

    A callable may be passed for ``legacy_row_balance``; it is invoked only on
    the legacy branch, which makes the selector safe for costly legacy paths.

    ``individual_item_balance`` / ``effective_mode`` let a list caller supply
    values it already batched for many rows; omitted, each is read per row.
    """
    mode = effective_mode or resolve_effective_cif_mode(licence)
    raw_override = getattr(licence, "individual_item_cif_override", None)
    # `balance_cif_fc` is the legacy/display availability alias and may be a
    # licence-wide shared pool.  Individual mode must instead use the live
    # debit/credit ledger for this *persisted import-row primary key*.
    # Never derive this from HSN, product/SION labels, serials, or UI order.
    if individual_item_balance is not None:
        individual = _decimal(individual_item_balance)
    elif getattr(item, "pk", None) is not None:
        from apps.license.services.balance_calculator import ItemBalanceCalculator
        individual = _decimal(ItemBalanceCalculator.calculate_item_balance(item))
    else:
        # Lightweight projections/tests may not be persisted models. They
        # carry an already supplied source-row balance; real request paths
        # always take the PK-backed live ledger branch above.
        individual = _decimal(getattr(item, "balance_cif_fc", 0))

    # Resolve the licence balance once for diagnostics and shared-pool output.
    cached = getattr(licence, "_effective_cif_license_balance", None)
    if cached is None:
        cached = _decimal(licence.get_balance_cif)
        setattr(licence, "_effective_cif_license_balance", cached)

    if mode == INDIVIDUAL_ITEM:
        # An item can never spend more than the licence still has (D-A), and a
        # row with no CIF of its own has no individual ceiling: it falls back to
        # the live licence balance.  Without this, a zero-CIF row on an
        # individual licence inherited the whole export CIF (ignoring
        # allotments) and let allotments exceed the licence balance.
        item_cif = getattr(item, "cif_fc", None)
        if item_cif is not None and _decimal(item_cif) <= 0:
            effective = _decimal(cached)
        else:
            effective = min(individual, _decimal(cached))
        # A raw balance remains visible for audit/display.  Mutation callers
        # cap executable availability separately with max(value, 0).
        legacy = _decimal(legacy_row_balance() if callable(legacy_row_balance) else legacy_row_balance)
        source = "IMPORT_ITEM_CIF"
    else:
        # False/null uses the licence-wide balance CIF.  The item-level value
        # is only shown when the explicit individual-item override is enabled.
        legacy = _decimal(legacy_row_balance() if callable(legacy_row_balance) else legacy_row_balance)
        effective = _decimal(cached)
        source = "LICENSE"

    return EffectiveCifProjection(
        raw_override=raw_override,
        effective_mode=mode,
        legacy_row_balance=legacy,
        individual_item_balance=individual,
        license_balance_cif=_decimal(cached),
        effective_row_balance=effective,
        balance_source=source,
        footer_totals={"effective_balance_cif": effective},
        diagnostics={"executable_available_cif": max(effective, Decimal("0"))},
    )


def effective_source_row_cif_available(
    *, licence, item, legacy_available: Decimal | Any | Callable[[], Any],
    individual_item_balance: Decimal | None = None, effective_mode: str | None = None,
) -> Decimal:
    """Return the executable CIF ceiling for one persisted import source row.

    This is the mutation/candidate entry point.  Callers provide their existing
    legacy availability expression, which is evaluated unchanged for NULL and
    False.  Only a literal True reads the item's ledger balance, keyed by the
    persisted import-row primary key.  It deliberately has no HSN/product/SION
    arguments, making accidental label/group based attribution impossible.
    """
    projection = project_effective_item_cif(
        licence=licence,
        item=item,
        legacy_row_balance=legacy_available,
        individual_item_balance=individual_item_balance,
        effective_mode=effective_mode,
    )
    return max(projection.effective_row_balance, Decimal("0"))


def live_source_row_ceiling(*, licence, item, addback: Decimal = Decimal("0")) -> Decimal:
    """Executable CIF ceiling for a source row read from live data, plus ``addback`` (the row's own persisted debit).

    ``project_effective_item_cif`` memoises the licence balance on the instance; an instance loaded before a lock
    would then defeat a re-check made under it, so the memo is dropped first. Use this for every check-then-write.
    """
    licence.__dict__.pop("_effective_cif_license_balance", None)
    return effective_source_row_cif_available(
        licence=licence, item=item,
        legacy_available=lambda: Decimal(str(item.available_value_calculated or 0)),
    ) + addback


def lock_licences_then_sources(source_ids) -> None:
    """Row-lock the licences of the given import items (by pk), then the items (by id).

    Global lock order for anything that locks both: LICENCE first, then its import items. Planning, replan,
    auto-plan, ``item_plan`` and licence edits already work that way; BOE, trade and allotment ``allocate_items``
    follow it so they cannot deadlock against them. Must run inside ``transaction.atomic``.
    """
    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel
    ids = sorted({i for i in source_ids if isinstance(i, int)})
    if not ids:
        return
    # The licence ids come from an unlocked read: an item never changes licence, so it is stable until the locks are held.
    licence_ids = set(LicenseImportItemsModel.objects.filter(pk__in=ids).values_list("license_id", flat=True))
    list(LicenseDetailsModel.objects.select_for_update().filter(pk__in=licence_ids).order_by("pk"))
    list(LicenseImportItemsModel.objects.select_for_update(of=("self",)).filter(pk__in=ids).order_by("pk"))
