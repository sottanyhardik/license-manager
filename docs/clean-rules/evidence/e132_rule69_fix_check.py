import copy, json
from apps.license.models import SionPlanningRule as R, LicenseImportItemsModel as I
from apps.license.services.sion_rule_engine import evaluate_expression, validate_expression, normalize_expression
split=R.objects.get(pk=58); pko=R.objects.get(pk=69); cheese=R.objects.get(pk=39)
proposed=copy.deepcopy(pko.expression)
assert proposed["conditions"][0]["operator"]=="OR"
proposed["conditions"][0]["operator"]="AND"          # the one-word change
validate_expression(normalize_expression(proposed))   # the rule editor's own validator accepts it
cnt={"69_now":0,"69_proposed":0,"pairs_overlapping_now":0,"pairs_overlapping_proposed":0,"lines_69_loses":0,"lines_69_gains":0}
for it in I.objects.filter(license__export_license__norm_class__norm_class="E132").select_related("hs_code").distinct().iterator():
    ctx={"hs_code": it.hs_code.hs_code if it.hs_code_id else "", "description": it.description or "", "item_key":"", "unit": it.unit or "kg"}
    s=evaluate_expression(split.expression,ctx); a=evaluate_expression(pko.expression,ctx); b=evaluate_expression(proposed,ctx); c=evaluate_expression(cheese.expression,ctx)
    cnt["69_now"]+=a; cnt["69_proposed"]+=b
    cnt["pairs_overlapping_now"]+= (s and a) + (c and a) + (s and c)
    cnt["pairs_overlapping_proposed"]+= (s and b) + (c and b) + (s and c)
    cnt["lines_69_loses"]+= (a and not b); cnt["lines_69_gains"]+= (b and not a)
print(cnt)
json.dump(proposed, open("/tmp/inc11/rule69_proposed.json","w"))
print("--- lines rule 69 would lose that the split does NOT claim:")
k=0
for it in I.objects.filter(license__export_license__norm_class__norm_class="E132").select_related("hs_code","license").distinct().iterator():
    ctx={"hs_code": it.hs_code.hs_code if it.hs_code_id else "", "description": it.description or "", "item_key":"", "unit": it.unit or "kg"}
    s=evaluate_expression(split.expression,ctx); a=evaluate_expression(pko.expression,ctx); b=evaluate_expression(proposed,ctx)
    if a and not b and not s:
        k+=1; print(it.pk, it.license.license_number, repr(ctx["hs_code"]), repr(ctx["description"][:110]))
print("count", k)
