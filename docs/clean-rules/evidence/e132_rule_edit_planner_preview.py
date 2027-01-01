import json
from decimal import Decimal as D
from django.db import transaction
from apps.core.models import SionNormClassModel
from apps.license.models import SionPlanningRule as R, LicenseItemPlan
import apps.license.services.sion_planning_execution as ex
P=json.load(open("/tmp/inc11/proposed_rules.json"))
sion=SionNormClassModel.objects.get(norm_class="E132")
plans_before=LicenseItemPlan.objects.count(); exp58=R.objects.get(pk=58).expression; exp69=R.objects.get(pk=69).expression
class RB(Exception): pass
def lines(res):
    out={}
    for lic in res:
        for ln in lic.get("lines",[]):
            out[(lic["license_number"], ln["import_item_id"], ln["item_name_id"], ln["planning_rule_id"], str(ln["unit_price"])[:6])]=(D(str(ln["requested_quantity"])), str(ln["unit_price"])[:8])
    return out
def preview(apply_edit):
    try:
        with transaction.atomic():
            if apply_edit:
                R.objects.filter(pk=58).update(expression=P["58"]); R.objects.filter(pk=69).update(expression=P["69"])
            r=ex.SionPlanningExecutionService.plan_sion(sion, persist=False); raise RB(r["results"])
    except RB as e: return e.args[0]
A=lines(preview(False)); B=lines(preview(True))
print("plan lines before:", len(A), "| after:", len(B))
removed=[k for k in A if k not in B]; added=[k for k in B if k not in A]
print("lines removed:", len(removed), "| lines added:", len(added))
from collections import Counter
print("removed by rule:", Counter(k[3] for k in removed)); print("added by rule:", Counter(k[3] for k in added))
tot=lambda d,rule: sum(v[0] for k,v in d.items() if k[3]==rule)
for rule in (58,69,39): print(f"rule {rule}: planned qty before {tot(A,rule):>16} after {tot(B,rule):>16}")
mixed=("0311052393","0311052394","0311052395")
print("mixed-line licences, plan lines before:", sorted((k[3],str(v[0]),v[1]) for k,v in A.items() if k[0] in mixed and k[3] in (58,69))[:6])
print("mixed-line licences, plan lines after: ", sorted((k[3],str(v[0]),v[1]) for k,v in B.items() if k[0] in mixed and k[3] in (58,69))[:8])
print("db unchanged:", LicenseItemPlan.objects.count()==plans_before, R.objects.get(pk=58).expression==exp58, R.objects.get(pk=69).expression==exp69)
