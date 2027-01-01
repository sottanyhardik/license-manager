import csv, math
from decimal import Decimal as D
from django.db.models import Sum
from apps.license.models import LicenseImportItemsModel as I
from apps.bill_of_entry.models import RowDetails, genuinely_hidden_boe_ids
from apps.core.constants import DEBIT
from apps.license.services.balance_calculator import ItemBalanceCalculator as B
hidden_ids = genuinely_hidden_boe_ids()
hid = {r["sr_number"]: D(str(r["s"] or 0)) for r in RowDetails.objects.filter(transaction_type=DEBIT, bill_of_entry_id__in=hidden_ids).values("sr_number").annotate(s=Sum("qty"))}
ids=list(I.objects.order_by("pk").values_list("pk", flat=True))
rows=[]; cls={"match":0,"integer_floor_only":0,"hidden_boe":0,"stale_or_other":0}
tol=D("0.0005")
for k in range(0,len(ids),500):
    items=list(I.objects.filter(pk__in=ids[k:k+500]).select_related("license"))
    svc=B.calculate_available_quantity_for_items(items)
    for it in items:
        s=D(str(svc.get(it.pk,0))); st=D(str(it.available_quantity or 0)); h=hid.get(it.pk, D(0))
        if abs(s-st)<=tol: cls["match"]+=1; continue
        floor_s=D(math.floor(s))
        writer_expected=max(floor_s - (h if h else D(0)), D(0)) if h else floor_s   # writer counts hidden debits, floors to integer
        writer_expected=D(math.floor(max(s - h, D(0))))
        if not h and abs(st-floor_s)<=D("0.01"): kind="integer_floor_only"
        elif h and abs(st-writer_expected)<=D("0.01"): kind="hidden_boe"
        else: kind="stale_or_other"
        cls[kind]+=1
        rows.append([it.pk,it.license.license_number,it.serial_number,str(it.quantity),str(st),str(s),str(s-st),str(h),kind])
rows.sort(key=lambda r:(r[8], -abs(D(r[6]))))
with open("/tmp/inc11/item_qty_diff.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["import_item_id","license_number","serial","quantity","stored_available_qty","service_available_qty","service_minus_stored","hidden_boe_debit_qty","kind"]); w.writerows(rows)
print(cls, "total", sum(cls.values()))
for kd in ("hidden_boe","stale_or_other"):
    print(kd, [r for r in rows if r[8]==kd][:2])
