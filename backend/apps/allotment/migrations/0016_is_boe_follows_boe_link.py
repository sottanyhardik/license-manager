"""Owner decision 2027-01-01: the BOE link is the authority for AllotmentModel.is_boe.

Aligns the cached flag with the link (4,809 linked-but-False and 12 True-without-link on the snapshot reviewed).
Queryset updates only: no save() signals and no modified_on change, so history is not rewritten. Balance maths already
used the link, so no balance changes. The reverse is a no-op: the previous values were stale by definition; the list of
affected rows is produced by docs/clean-rules/evidence/is_boe_mismatches.py BEFORE migrating if a record is needed.
"""
from django.db import migrations
from django.db.models import Exists, OuterRef


def align_is_boe(apps, schema_editor):
    Allotment = apps.get_model("allotment", "AllotmentModel")
    Through = apps.get_model("bill_of_entry", "BillOfEntryModel").allotment.through
    linked = Exists(Through.objects.filter(allotmentmodel_id=OuterRef("pk")))
    Allotment.objects.filter(is_boe=False).filter(linked).update(is_boe=True)
    Allotment.objects.filter(is_boe=True).filter(~linked).update(is_boe=False)


class Migration(migrations.Migration):
    dependencies = [
        ("allotment", "0015_plan_identity_to_business_dimensions"),
        ("bill_of_entry", "0001_initial"),
    ]
    operations = [migrations.RunPython(align_is_boe, reverse_code=migrations.RunPython.noop)]
