"""Plan All step: link unlinked import items to the Item Name of the active planning rule that matches them.

Owner decision 2026-12-22 (docs/decisions/2026-12-22-rule-driven-auto-mapping-in-plan-all.md): no manual approval is
needed when a planning rule matches. Writes go through ``import_item_approval.approve`` (source PLANNING_RULE) so
versions, MappingChange and audit are reused. An identity (description + HSN) is only written when every matching record
is unlinked or already on the target, so an existing link, approval or override is never changed (a differing link is overridden by the rule match; protected rows are skipped).
"""
import logging
from collections import Counter
from decimal import Decimal

from apps.core.models import ItemNameModel, ItemNameNormMembership
from apps.license.models import ImportItemNameOverride, LicenseImportItemsModel, SionPlanningRule
from apps.license.models.description_mapping import ImportItemMappingApproval as A
from apps.license.services.product_intelligence import description_mapping as dm, import_item_approval as ia
from apps.license.services.norm_import_mapping import configured_source_ids
from apps.license.services.sion_rule_engine import _item_context, evaluate_expression

logger = logging.getLogger(__name__)


AMBIGUOUS = object()  # rules of different SIONs match one line with different targets: owner decides, nothing is written


def _ctx(item):
    """Same evaluation context as planning: the real (capped) licence balance, set by `_set_balance`; never a made-up 0."""
    return _item_context(item, getattr(item, "_rule_balance", Decimal("0")))


def _set_balance(items, license_id) -> None:
    from apps.license.services.balance_calculator import LicenseBalanceCalculator

    balance = max(LicenseBalanceCalculator.calculate_financial_balance_for_licenses([license_id]).get(license_id, Decimal("0")), Decimal("0"))
    for item in items:
        item._rule_balance = balance


def _matching_rule(rules, item):
    """First matching rule per SION (priority is only comparable inside one SION); None, a rule, or AMBIGUOUS."""
    context = _ctx(item)
    first = {}
    for rule in rules:
        if rule.sion_id not in first and str(item.unit).casefold() == str(rule.unit).casefold() \
                and evaluate_expression(rule.expression, context):
            first[rule.sion_id] = rule
    if len(first) > 1 and len({_target_ids(r, item) for r in first.values()}) > 1:
        return AMBIGUOUS
    return next(iter(first.values()), None)


def _human_protected(items) -> dict:
    """Rows the rule must not write. Owner decision 2026-12-22: a rule match overrides human approvals and clears too;
    a norm confirmation is replaced too (owner 2026-12-23); only row overrides stay protected."""
    protected = ia.protected_import_item_ids(i.pk for i in items)
    return {pk: why for pk, why in protected.items() if why not in ("approved", "cleared", "reapproval", "norm_approval")}


def _release_norm_confirmation(records, ids) -> None:
    """A saved norm confirmation names ONE parent Item Name; when the rule links something else (or more), the rule wins
    and the confirmation is released (audited) so the line carries the rule's Item Names."""
    from apps.license.models import ProductIntelAuditEvent

    held = [r for r in records if r.confirmed_norm_parent_id]
    if not held:
        return
    parents = dict(ItemNameNormMembership.objects.filter(pk__in={r.confirmed_norm_parent_id for r in held}).values_list("pk", "parent_id"))
    drop = [r.pk for r in held if list(ids) != [parents.get(r.confirmed_norm_parent_id)]]
    if drop:
        LicenseImportItemsModel.objects.filter(pk__in=drop).update(confirmed_norm_parent_id=None)
        for r in held:
            if r.pk in drop:
                r.confirmed_norm_parent_id = None
        ProductIntelAuditEvent.objects.create(action="rule_released_norm_confirmation", detail={"import_item_ids": drop, "item_ids": list(ids)})


def _map_identity(description, hsn, ids, user) -> str:
    """Link one (description, HSN) identity; returns the counter name. Human approvals/overrides are never changed."""
    ids = sorted(ids)
    records = ia.records_for(description, hsn)
    links = ia._current_links(r.pk for r in records)
    current = {r.pk: sorted(links.get(r.pk, [])) for r in records}
    existing = ia.decisions_for({(description, hsn)}, active_only=False).get((description, hsn))
    if records and all(c == ids for c in current.values()):
        # Linked but never approved (e.g. legacy links): record the rule's approval so Product Mapping stops listing it pending.
        if (existing is None or not existing.is_active or sorted(existing.approved_item_ids) != ids
                or any(r.mapping_reapproval_required for r in records)):
            try:
                ia.approve(description=description, hsn=hsn, user=user, source=A.PLANNING_RULE, allow_new_hsn_chapter=True, norm_override=True, confirm_reapproval=True,
                           expected_version=existing.version if existing else 0,
                           item_ids=ids, allow_multiple=True)  # item_ids also replaces an earlier multi-name approval
            except (ia.ApprovalConcurrencyError, ia.MatchValidationError):
                return "conflicts"
        return "already_mapped"
    _release_norm_confirmation(records, ids)
    # The records approve() will actually touch: it skips row overrides, norm-configured and reapproval-required rows.
    skipped = set(ImportItemNameOverride.objects.filter(import_item_id__in=current).values_list("import_item_id", flat=True))
    skipped |= set(configured_source_ids(records, confirmed_only=True))  # rules override the norm workflow (owner 2026-12-23)
    eligible = [r for r in records if r.pk not in skipped]
    todo = [r for r in eligible if current[r.pk] != ids]
    if not todo:
        return "already_mapped"
    items = list(ItemNameModel.objects.prefetch_related("norms").select_related("sion_norm_class").filter(pk__in=ids, is_active=True))
    if len(items) != len(ids):
        return "errors"
    legit, chapters = dm._legit_sions(items), dm._chapters(ids, [r.pk for r in eligible])
    sions = dm._licence_sions(r.license_id for r in eligible)
    # The rule's configured Item Name is the authority for the HSN chapter; only SION legitimacy can block a rule-made link.
    if all(dm._conflict(r, items, legit, chapters, sions, check_hsn_chapter=False)[0] for r in todo):
        # The same description+HSN on a licence of ANOTHER norm (Item Name not legitimate there) is not this norm's conflict:
        # its own norm's rules decide it. Only a conflict with nothing linked to the target is a real one.
        if any(current[r.pk] == ids for r in eligible):
            return "already_mapped"
        return "conflicts"  # nothing would link: approve() would store an approval that links nothing
    try:
        result = ia.approve(description=description, hsn=hsn, user=user, source=A.PLANNING_RULE, allow_new_hsn_chapter=True, norm_override=True, confirm_reapproval=True,
                            expected_version=existing.version if existing else 0,
                            item_ids=ids, allow_multiple=True)  # item_ids also replaces an earlier multi-name approval
    except (ia.ApprovalConcurrencyError, ia.MatchValidationError):
        return "conflicts"
    if not result["applied"]:
        return "conflicts"
    return "overridden" if any(current[r.pk] for r in todo) else "mapped"


def _members(rule, parent_id, item) -> list:
    """The planning-group members of ``parent_id`` that follow this line. A member with its own condition is linked only
    when the line matches it; one without a condition always follows the group."""
    cache = rule.__dict__.setdefault("_group", {})  # one query per parent per run
    if parent_id not in cache:
        from apps.license.services.group_membership_sync import members_for
        cache[parent_id] = [(m.product_id, m.match_expression) for m in members_for(rule.sion_id, parent_id)]
    ctx = _ctx(item) if any(e for _, e in cache[parent_id]) else None
    return [i for i, e in cache[parent_id] if i != parent_id and (not e or evaluate_expression(e, ctx))]


def _parent_follows(rule, parent_id, item) -> bool:
    """The group parent's own Link rule: the parent is linked to the line only when it matches (no rule = always)."""
    cache = rule.__dict__.setdefault("_parent_rules", {})
    if parent_id not in cache:
        from apps.core.models import ItemNameNormMembership
        cache[parent_id] = (ItemNameNormMembership.objects.filter(norm_id=rule.sion_id, parent_id=parent_id, is_active=True)
                            .values_list("match_expression", flat=True).first())
    expression = cache[parent_id]
    return not expression or evaluate_expression(expression, _ctx(item))


def _with_parent(rule, parent_id, item) -> tuple:
    """(parent if it follows this line, its members that follow it)."""
    members = _members(rule, parent_id, item)
    return (parent_id, *members) if _parent_follows(rule, parent_id, item) else tuple(members)


def _target_ids(rule, item) -> tuple:
    """Item Names a matched rule links to the line (configured on the rule, never derived from its name).

    Single-item rule: its Item Name + its group members. Split-by-%: every share's Item Name (largest first) + each one's
    group members; the planner splits the quantity between the shares. Split-by-unit-value: the lowest price row only (two
    links read as "Unmapped Item" in the pivot; the planner still splits across the price rows). No Item Name: () = owner.
    """
    if rule.import_item_id is not None:
        return _with_parent(rule, rule.import_item_id, item)
    if rule.strategy == "SPLIT_BY_PERCENT":
        rows = sorted((r for r in rule.percentage_rows.all() if r.import_item_id), key=lambda r: (-r.percentage, r.priority, r.pk))
        return tuple(dict.fromkeys(i for r in rows for i in _with_parent(rule, r.import_item_id, item)))
    if rule.strategy != "SPLIT_BY_UNIT_VALUE":
        return ()
    rows = sorted((r for r in rule.unit_value_rows.all() if r.import_item_id),
                  key=lambda r: (r.max_unit_price, r.min_unit_price, r.pk))
    return (rows[0].import_item_id,) if rows else ()


def _register_group_sion(rule, target) -> None:
    """A group member the rule configures is legitimate for the rule's own SION (and only that one): register it, once."""
    done = rule.__dict__.setdefault("_sion_registered", set())
    for item in ItemNameModel.objects.filter(pk__in=set(target) - done - {rule.import_item_id}):
        if not item.norms.filter(pk=rule.sion_id).exists():
            item.norms.add(rule.sion_id)
    done.update(target)


def map_licence_by_rules(license_id: int, user=None) -> Counter:
    """Counters: evaluated, matched, mapped, already_mapped, overridden, conflicts, unmatched, multi_target."""
    counts = Counter()
    items = list(LicenseImportItemsModel.objects.filter(license_id=license_id).select_related("hs_code")
                 .prefetch_related("items").order_by("pk"))
    sion_ids = set(LicenseImportItemsModel.objects.filter(license_id=license_id)
                   .values_list("license__export_license__norm_class_id", flat=True)) - {None}
    rules = list(SionPlanningRule.objects.filter(sion_id__in=sion_ids, is_active=True).order_by("priority", "pk")
                 .prefetch_related("unit_value_rows", "percentage_rows"))
    _set_balance(items, license_id)
    protected = _human_protected(items)
    targets = {}
    for item in items:
        counts["evaluated"] += 1
        if not (item.description or "").strip():
            continue
        rule = _matching_rule(rules, item)
        if rule is AMBIGUOUS:
            counts["conflicts"] += 1
            continue
        if item.pk in protected:
            target = _target_ids(rule, item) if rule else ()
            if target and not set(target) <= {i.pk for i in item.items.all()}:
                counts["manual_kept"] += 1  # a human decision disagrees with the rule: reported, never changed
            continue
        if rule is None:
            counts["unmatched"] += 1
        elif not (target := _target_ids(rule, item)):
            counts["multi_target"] += 1  # percentage / group split, or no price band: left to the owner
        else:
            counts["matched"] += 1
            _register_group_sion(rule, target)
            targets.setdefault((item.description, ia.clean_hsn(item.hs_code.hs_code if item.hs_code_id else "")), set()).add(target)
    for (description, hsn), id_sets in targets.items():
        if len(id_sets) > 1:
            counts["conflicts"] += 1  # competing rules give different targets for the same identity
            continue
        try:
            counts[_map_identity(description, hsn, next(iter(id_sets)), user)] += 1
        except Exception:  # noqa: BLE001 - one identity must never stop the licence from being planned
            logger.exception("rule_auto_mapping_failed license=%s hsn=%s", license_id, hsn)
            counts["errors"] += 1
    return counts


def verify_licence_mapping(license_id: int) -> dict:
    """Phase-1 gate: re-read the database and check every rule-matched import item is linked to its rule's Item Name.

    A link a human decided (approval / override / cleared) is accepted as saved. Returns ``checked``, ``verified`` and
    the ``missing`` import item ids; planning must not start for the licence while ``missing`` is non-empty.
    """
    items = list(LicenseImportItemsModel.objects.filter(license_id=license_id).select_related("hs_code")
                 .prefetch_related("items").order_by("pk"))
    sion_ids = set(LicenseImportItemsModel.objects.filter(license_id=license_id)
                   .values_list("license__export_license__norm_class_id", flat=True)) - {None}
    rules = list(SionPlanningRule.objects.filter(sion_id__in=sion_ids, is_active=True).order_by("priority", "pk")
                 .prefetch_related("unit_value_rows", "percentage_rows"))
    _set_balance(items, license_id)
    protected = _human_protected(items)
    checked, missing = 0, []
    for item in items:
        if item.pk in protected or not (item.description or "").strip():
            continue
        rule = _matching_rule(rules, item)
        target = _target_ids(rule, item) if rule and rule is not AMBIGUOUS else ()
        if not target:
            continue
        checked += 1
        if set(target) <= {i.pk for i in item.items.all()}:
            continue
        missing.append(item.pk)
    return {"checked": checked, "verified": checked - len(missing), "missing": missing}
