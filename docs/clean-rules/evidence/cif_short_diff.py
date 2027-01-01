import sys, types, json
from decimal import Decimal
from django.db import transaction
from apps.core.models import SionNormClassModel
from apps.license.models import LicenseItemPlan, LicenseImportItemsModel, LicenseDetailsModel
import apps.license.services.sion_planning_execution as cur
from apps.license.services.canonical_planning_service import CanonicalPlanningService as C, quantize_cif

src = open(cur.__file__).read()
A = """            if price > 0 and remaining_waterfall_cif.is_finite():
                affordable_quantity = (remaining_waterfall_cif / price).quantize(
                    Decimal("0.001"), rounding=ROUND_DOWN,
                )
                allocated_quantity = min(allocated_quantity, affordable_quantity)
"""
B = """                allocated_quantity = min(
                    allocated_quantity,
                    (item_cif_before / price).quantize(Decimal("0.001"), rounding=ROUND_DOWN),
                )
"""
assert A in src and B in src
var = types.ModuleType("sion_exec_variant"); var.__package__ = "apps.license.services"; var.__file__ = cur.__file__
sys.modules["sion_exec_variant"] = var
exec(compile(src.replace(A, "").replace(B, ""), cur.__file__, "exec"), var.__dict__)

class Rollback(Exception): pass
def preview(mod, sion):
    try:
        with transaction.atomic():
            r = mod.SionPlanningExecutionService.plan_sion(sion, persist=False)
            raise Rollback(r["results"])
    except Rollback as e:
        return e.args[0]

def finalize(res, use_ceiling=False):
    lic = LicenseDetailsModel.objects.get(pk=res["license_id"])
    items = {i.id: i for i in LicenseImportItemsModel.objects.filter(license_id=lic.pk).select_related("hs_code").prefetch_related("items")}
    opening = quantize_cif(max(lic.get_balance_cif or Decimal("0"), Decimal("0")))
    if use_ceiling:
        opening = min(opening, quantize_cif(Decimal(str(res["new_plan_cif_ceiling"]))))
    norm = C._normalize_request(res["lines"])
    allocated, remaining = C._run_waterfall(norm, items, opening)
    return allocated, opening

before = LicenseItemPlan.objects.count()
rows, summary = [], {}
for sion in SionNormClassModel.objects.filter(norm_class__in=["E1","E5","E126","E132"]).order_by("norm_class"):
    pa, pb = {r["license_id"]: r for r in preview(cur, sion) if r.get("lines")}, {r["license_id"]: r for r in preview(var, sion) if r.get("lines")}
    s = dict(licences_now=len(pa), licences_variant=len(pb), licences_changed=0, over_ceiling_now=0, over_ceiling_var=0, lines_changed=0, qty_now=Decimal(0), qty_var=Decimal(0), cif_now=Decimal(0), cif_var=Decimal(0))
    for lid in sorted(set(pa) | set(pb)):
        fa = finalize(pa[lid])[0] if lid in pa else []
        fb = finalize(pb[lid], use_ceiling=True)[0] if lid in pb else []
        ka = {(x["import_item_id"], x["item_name_id"], x["planning_rule_id"]): x for x in fa}
        kb = {(x["import_item_id"], x["item_name_id"], x["planning_rule_id"]): x for x in fb}
        changed = False
        ceil = Decimal(str(pa.get(lid, pb.get(lid))["new_plan_cif_ceiling"]))
        s["over_ceiling_now"] += sum(x["planned_cif_fc"] for x in fa) > ceil + Decimal("0.01")
        s["over_ceiling_var"] += sum(x["planned_cif_fc"] for x in fb) > ceil + Decimal("0.01")
        for k in sorted(set(ka) | set(kb), key=str):
            a, b = ka.get(k), kb.get(k)
            qa = a["allocated_quantity"] if a else Decimal(0); qb = b["allocated_quantity"] if b else Decimal(0)
            ca = a["planned_cif_fc"] if a else Decimal(0); cb = b["planned_cif_fc"] if b else Decimal(0)
            s["qty_now"] += qa; s["qty_var"] += qb; s["cif_now"] += ca; s["cif_var"] += cb
            if (qa, ca) != (qb, cb) or (a and b and a["unit_price"] != b["unit_price"]):
                changed = True; s["lines_changed"] += 1
                rows.append([sion.norm_class, lid, pa.get(lid, pb.get(lid))["license_number"], k[0], k[2],
                             str(qa), str(qb), str(a["unit_price"]) if a else "-", str(b["unit_price"]) if b else "-", str(ca), str(cb)])
        s["licences_changed"] += changed
    summary[sion.norm_class] = {k: str(v) for k, v in s.items()}
print(json.dumps(summary, indent=1))
json.dump(rows, open("/tmp/inc11/rows.json", "w"))
print("changed rows:", len(rows), "| LicenseItemPlan before/after:", before, LicenseItemPlan.objects.count())
