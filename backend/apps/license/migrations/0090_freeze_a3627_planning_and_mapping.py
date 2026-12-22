"""Freeze the A3627 norm: planning rules, Item Name masters and human-made import-item mapping approvals.

Data snapshot: ``data/a3627_freeze_2026_12_22.json`` (taken from the reviewed local DB). After this migration the server
only needs "Plan All" — rule-made approvals are recreated by the planning-rule auto-mapping, so they are not frozen.

Rows are matched by natural key, never by id: masters (name — globally unique), rules (norm, name), approvals (key_hash, hsn_code).
  * masters   — created when missing; existing masters are left untouched (master-data sync owns them).
  * rules     — LOCAL WINS: an existing server rule with the same (norm, name) is overwritten (previous values printed).
  * approvals — LOCAL WINS: a differing server item is replaced through a REVISE history row (previous item kept).
Reverse: approvals created here are deactivated and revised ones restored from their history row; rules and masters are kept.
"""
import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations

TAG = "freeze_a3627_2026_12_22"
SNAPSHOT = Path(__file__).parent / "data" / "a3627_freeze_2026_12_22.json"
RULE_FIELDS = ("stable_key", "execution_output", "expression", "unit", "priority", "is_active", "rule_type", "rule_group_id", "strategy")
RULE_DECIMALS = ("max_unit_price", "percentage_constraint", "cif_restriction_percentage")


def _dec(value):
    return None if value is None else Decimal(value)


def forwards(apps, schema_editor):
    Norm, Item = apps.get_model("core", "SionNormClassModel"), apps.get_model("core", "ItemNameModel")
    Rule, Approval, Version = (apps.get_model("license", n) for n in ("SionPlanningRule", "ImportItemMappingApproval", "ImportItemMappingApprovalVersion"))
    data = json.loads(SNAPSHOT.read_text())
    norms = {n.norm_class: n for n in Norm.objects.all()}
    if data["norm"] not in norms:
        print(f"  {TAG}: norm {data['norm']} missing on this database — nothing frozen")
        return

    def find_item(ref):
        if not ref:
            return None
        return Item.objects.filter(name=ref["name"]).first()  # Item Name is globally unique

    created = 0
    for row in data["items"]:
        if find_item(row) is None:
            item = Item.objects.create(name=row["name"], sion_norm_class=norms.get(row["norm"]) if row["norm"] else None, is_active=row["is_active"],
                                       restriction_percentage=_dec(row["restriction_percentage"]), display_order=row["display_order"])
            created += 1
        else:
            item = find_item(row)
        item.norms.add(*[norms[c] for c in row["norms"] if c in norms])
    missing = [r["name"] for r in data["items"] if find_item(r) is None]
    print(f"  {TAG}: masters created {created}, missing {missing}")

    rules = overwritten = 0
    for row in data["rules"]:
        item = find_item(row["item"])
        if row["item"] and item is None:
            print(f"  {TAG}: rule {row['name']!r} skipped — Item Name {row['item']} not found")
            continue
        values = {**{f: row[f] for f in RULE_FIELDS}, **{f: _dec(row[f]) for f in RULE_DECIMALS}, "import_item": item}
        rule, was_created = Rule.objects.get_or_create(sion=norms[data["norm"]], name=row["name"], defaults=values)
        if not was_created:
            if any(getattr(rule, f) != v for f, v in values.items()):
                print(f"  {TAG}: overwriting server rule {rule.pk} {row['name']!r}: previous priority={rule.priority} active={rule.is_active} expression={rule.expression}")
                overwritten += 1
            for f, v in values.items():
                setattr(rule, f, v)
            rule.save()
        rules += 1
    print(f"  {TAG}: rules applied {rules} (overwritten {overwritten})")

    made = revised = same = 0
    for row in data["approvals"]:
        item = find_item(row["item"])
        if item is None:
            print(f"  {TAG}: approval {row['hsn_code']} {row['description'][:40]!r} skipped — Item Name {row['item']} not found")
            continue
        approval = Approval.objects.filter(key_hash=row["key_hash"], hsn_code=row["hsn_code"]).first()
        if approval is None:
            approval = Approval.objects.create(description_key=row["description_key"], key_hash=row["key_hash"], hsn_code=row["hsn_code"], description=row["description"],
                                               item=item, status=row["status"], source=row["source"], is_active=True)
            Version.objects.create(approval=approval, version=approval.version, action="CREATE", item_id=item.pk, status=approval.status, detail={"freeze": TAG})
            made += 1
        elif approval.item_id == item.pk and approval.status == row["status"] and approval.is_active:
            same += 1
        else:
            Version.objects.create(approval=approval, version=approval.version + 1, action="REVISE", item_id=item.pk, previous_item_id=approval.item_id,
                                   previous_status=approval.status, status=row["status"],
                                   detail={"freeze": TAG, "previous_active": approval.is_active, "previous_source": approval.source})
            approval.item, approval.status, approval.source, approval.is_active, approval.version = item, row["status"], row["source"], True, approval.version + 1
            approval.save()
            revised += 1
    print(f"  {TAG}: approvals created {made}, revised {revised}, already identical {same}")


def backwards(apps, schema_editor):
    Approval, Version = apps.get_model("license", "ImportItemMappingApproval"), apps.get_model("license", "ImportItemMappingApprovalVersion")
    for version in Version.objects.filter(detail__freeze=TAG).order_by("-pk"):
        approval = Approval.objects.get(pk=version.approval_id)  # fresh row: an older CREATE must not overwrite a newer restore
        if version.action == "CREATE":
            approval.is_active = False
        else:
            approval.item_id, approval.status = version.previous_item_id, version.previous_status
            approval.is_active = version.detail.get("previous_active", True)
            approval.source = version.detail.get("previous_source", approval.source)
            approval.version = version.version - 1
        approval.save()


class Migration(migrations.Migration):
    dependencies = [("core", "0023_e132_group1_item_memberships"), ("license", "0089_approval_source_planning_rule")]
    operations = [migrations.RunPython(forwards, backwards)]
