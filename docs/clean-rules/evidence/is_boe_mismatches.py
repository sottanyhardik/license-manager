import csv
from django.db.models import Count
from apps.allotment.models import AllotmentModel
qs = AllotmentModel.objects.annotate(n=Count("bill_of_entry", distinct=True)).select_related("company")
rows=[]
for a in qs.iterator():
    linked = a.n > 0
    if a.is_boe != linked:
        rows.append([a.pk, a.company.name if a.company_id else "", a.item_name, a.invoice, a.estimated_arrival_date, a.is_boe, a.n, "set is_boe=True (linked)" if linked else "set is_boe=False (no link)"])
rows.sort(key=lambda r: (r[7], r[0]))
with open("/tmp/inc11/is_boe_mismatches.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["allotment_id","company","item_name","invoice","estimated_arrival","is_boe_now","linked_boe_count","proposed_fix"]); w.writerows(rows)
from collections import Counter
print(len(rows), Counter(r[7] for r in rows))
print(rows[:3])
