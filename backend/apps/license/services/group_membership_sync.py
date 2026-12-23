"""Planning item groups edited from a percentage rule row ("Group members").

A percentage row's import item is the pool parent; the selected members become its active norm-scoped child
memberships (``ItemNameChildMembership``), which ``group_pool_targets`` resolves to the parent's plan row.
Memberships are retired (is_active=False), never deleted, and the change is logged.
"""
import logging

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.core.models import ItemNameChildMembership, ItemNameNormMembership

logger = logging.getLogger(__name__)


def split_group_members(row_data):
    """(row fields without group_members, member item list or None when not supplied)."""
    fields = dict(row_data)
    fields.pop("group_member_conditions", None)  # read from ``row_data`` by the caller
    fields.pop("group_parent_condition", None)
    return fields, fields.pop("group_members", None)


def members_for(sion_id, parent_id):
    return list(
        ItemNameChildMembership.objects.filter(
            is_active=True, norm_parent__is_active=True, norm_parent__norm_id=sion_id, norm_parent__parent_id=parent_id,
        ).select_related("product").order_by("product__name")
    )


def validate_members(sion, rows):
    """A member may not be a row's own item, sit in two groups, or already belong to a group outside this rule."""
    parents = {r["import_item"].pk for r in rows if r.get("import_item")}
    seen = {}
    for row in rows:
        parent = row.get("import_item")
        for member in row.get("group_members") or []:
            if member.pk in parents:
                raise ValidationError({"percentage_rows": f"'{member.name}' is already a row item and cannot also be a group member."})
            if seen.setdefault(member.pk, parent.pk) != parent.pk:
                raise ValidationError({"percentage_rows": f"'{member.name}' is a member of more than one group."})
            if ItemNameChildMembership.objects.filter(
                is_active=True, product=member, norm_parent__is_active=True, norm_parent__norm=sion,
            ).exclude(norm_parent__parent_id__in=parents).exists():
                raise ValidationError({"percentage_rows": f"'{member.name}' already belongs to another group on {sion.norm_class}."})


@transaction.atomic
def sync_group_members(sion, parent, members, user=None, conditions=None):
    """Make ``members`` the exact active child set of (sion, parent). ``None`` leaves the group untouched.

    ``conditions``: {member id: match expression or empty} — only supplied members are updated (see ``match_expression``).
    """
    if members is None:
        return
    conditions = {int(k): (v or None) for k, v in (conditions or {}).items()}
    wanted = {m.pk: m for m in members if m.pk != parent.pk}
    existing = ItemNameNormMembership.objects.filter(norm=sion, parent=parent).first()
    if existing is None:
        if not wanted:
            return
        existing = ItemNameNormMembership.objects.create(norm=sion, parent=parent, is_active=True, created_by=user, modified_by=user)
    elif not existing.is_active and wanted:
        existing.is_active = True
        existing.modified_by = user
        existing.save(update_fields=["is_active", "modified_by", "modified_on"])
    seen = set()
    for child in ItemNameChildMembership.objects.filter(norm_parent=existing):
        seen.add(child.product_id)
        active = child.product_id in wanted
        expr_changed = active and child.product_id in conditions and child.match_expression != conditions[child.product_id]
        if child.is_active != active or expr_changed:
            child.is_active = active
            if expr_changed:
                child.match_expression = conditions[child.product_id]
            child.modified_by = user
            child.save(update_fields=["is_active", "match_expression", "modified_by", "modified_on"])
            logger.info("planning_group_member %s sion=%s parent=%s product=%s", "added" if active else "retired", sion.pk, parent.pk, child.product_id)
    for pk, product in wanted.items():
        if pk not in seen:
            ItemNameChildMembership.objects.create(norm_parent=existing, product=product, is_active=True, match_expression=conditions.get(pk),
                                                   created_by=user, modified_by=user)
            logger.info("planning_group_member added sion=%s parent=%s product=%s", sion.pk, parent.pk, pk)


def sync_parent_condition(sion, parent, data, user=None):
    """Save the group parent's own Link rule when ``data`` carries ``group_parent_condition`` (empty/None = always link).

    Stored on the norm membership; creating the (childless) membership only when a rule is actually set.
    """
    if parent is None or "group_parent_condition" not in data:
        return
    expression = data["group_parent_condition"] or None
    membership = ItemNameNormMembership.objects.filter(norm=sion, parent=parent).first()
    if membership is None:
        if not expression:
            return
        membership = ItemNameNormMembership(norm=sion, parent=parent, is_active=True, created_by=user)
    if membership.pk and membership.match_expression == expression and membership.is_active:
        return
    membership.match_expression = expression
    membership.is_active = True if expression else membership.is_active
    membership.modified_by = user
    membership.save()
