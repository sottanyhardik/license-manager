"""READ-ONLY dry run: rows a RUTILE 3.5 -> RUTILE and unmapped Aluminium Oxide -> item 93 merge would touch.

Writes nothing. Apply through the UI/approved merge path, then replan.
"""
from collections import Counter

from django.core.management.base import BaseCommand

from apps.core.models import ItemNameModel
from apps.license.models import LicenseImportItemsModel, LicenseItemPlan


class Command(BaseCommand):
    help = "Dry run only: list rows affected by the RUTILE and ALUMINIUM OXIDE merges."

    def handle(self, *args, **opts):
        out = self.stdout.write
        src, dst = ItemNameModel.objects.get(name="RUTILE 3.5"), ItemNameModel.objects.get(name="RUTILE")
        out(f"== RUTILE: repoint plans {src.id} '{src}' -> {dst.id} '{dst}'")
        plans = LicenseItemPlan.objects.filter(item_name=src).select_related("import_item__hs_code", "import_item__license")
        out(f"plans to repoint: {plans.count()}; licences to replan: {len({p.import_item.license_id for p in plans})}")
        for p in plans:
            i = p.import_item
            out(f"  plan {p.id} licence {i.license.license_number} import_item {i.id} hsn {i.hs_code.hs_code if i.hs_code_id else '-'}")
        clash = LicenseItemPlan.objects.filter(item_name=dst, import_item__in=[p.import_item_id for p in plans]).count()
        out(f"import items already planned under '{dst}' (would double-plan): {clash}")
        out(f"import items linked to '{src}' via M2M: {src.import_items.count() if hasattr(src, 'import_items') else 'n/a'}")

        al = ItemNameModel.objects.get(name="ALUMINIUM OXIDE, ZINC OXIDE, ZIRCONIUM OXIDE")
        out(f"\n== ALUMINIUM OXIDE: attach unmapped import rows to {al.id} '{al}'")
        rows = LicenseImportItemsModel.objects.filter(items__isnull=True, description__icontains="Aluminium Oxide").filter(
            description__icontains="Zirconium Oxide").select_related("license", "hs_code")
        out(f"unmapped rows: {rows.count()}; licences: {len({r.license_id for r in rows})}")
        hsn = Counter(r.hs_code.hs_code if r.hs_code_id else "-" for r in rows)
        out(f"HSN mix of unmapped rows: {dict(hsn)}")
        mapped = Counter(LicenseImportItemsModel.objects.filter(items=al).values_list("hs_code__hs_code", flat=True))
        out(f"HSN mix already on {al.id}: {dict(mapped)}")
        for r in rows:
            out(f"  item {r.id} licence {r.license.license_number} hsn {r.hs_code.hs_code if r.hs_code_id else '-'} qty {r.quantity}")
