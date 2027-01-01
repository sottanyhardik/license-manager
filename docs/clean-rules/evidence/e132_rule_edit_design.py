import copy, json
from collections import Counter
from apps.license.models import SionPlanningRule as R, LicenseImportItemsModel as I
from apps.license.services.sion_rule_engine import evaluate_expression as ev, validate_expression, normalize_expression
r58=R.objects.get(pk=58); r69=R.objects.get(pk=69); r39=R.objects.get(pk=39)
n69=copy.deepcopy(r69.expression); assert n69["conditions"][0]["operator"]=="OR"; n69["conditions"][0]["operator"]="AND"
n58=copy.deepcopy(r58.expression)
assert n58["conditions"][2]=={"field":"PRODUCT_DESCRIPTION","value":"CHEESE","comparator":"NOT_CONTAINS"}
n58["conditions"][2]={"operator":"OR","conditions":[{"field":"HSN","value":"0406","comparator":"NOT_STARTS_WITH"},{"field":"PRODUCT_DESCRIPTION","value":"CHEESE","comparator":"NOT_CONTAINS"}]}
for name,e in (("58'",n58),("69'",n69)): validate_expression(normalize_expression(e)); print(name,"passes the editor validator")
def sig(e58,e69,ctx): return tuple(l for l,e in (("58",e58),("39",r39.expression),("69",e69)) if ev(e,ctx))
before=Counter(); after=Counter(); moves=Counter(); overlaps_after=0; changed=[]
for it in I.objects.filter(license__export_license__norm_class__norm_class="E132").select_related("hs_code","license").distinct().iterator():
    ctx={"hs_code": it.hs_code.hs_code if it.hs_code_id else "", "description": it.description or "", "item_key":"", "unit": it.unit or "kg"}
    b=sig(r58.expression,r69.expression,ctx); a=sig(n58,n69,ctx)
    before[b]+=1; after[a]+=1
    if len(a)>1: overlaps_after+=1
    if a!=b: moves[(b,a)]+=1; changed.append((it.pk,it.license.license_number,b,a))
print("BEFORE", dict(before)); print("AFTER ", dict(after)); print("overlapping lines after:", overlaps_after)
print("classification changes:", dict(moves))
print("changed lines:", len(changed))
json.dump({"58":n58,"69":n69,"old58":r58.expression,"old69":r69.expression}, open("/tmp/inc11/proposed_rules.json","w"), indent=1)
