"""Read-only API timing at real data scale. Run: backend/.venv/bin/python backend/manage.py shell -c "exec(open('scripts/qa/api_perf.py').read())"
GET requests only, as an existing superuser (force_authenticate), in-process (APIClient). Records wall time, SQL query count and DB time per endpoint,
cold (first call) and warm (second call). Never writes: no POST/PUT/PATCH/DELETE, no export/update-balance actions."""
import json, signal, time
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

LIMIT_S = 180
ENDPOINTS = [
    "dashboard/", "licenses/?page_size=25", "licenses/?page_size=25&search=3411", "allotments/?page_size=25", "bill-of-entries/?page_size=25", "trades/?page_size=25",
    "incentive-licenses/?page_size=25", "license-ledger/summary/", "license-ledger/?page_size=25",
    "reports/active-licenses/", "reports/expiring-licenses/", "reports/item-pivot/?format=json&days=30&min_balance=200&license_status=active",
    "reports/item-pivot/?format=json&days=30&sion_norm=E1&min_balance=200&license_status=active",
    "reports/item-report/?min_balance=200", "reports/planned-report/", "reports/license-purchase-profit/", "licenses/active-dfia-report/",
    "inventory-balance/summary/", "item-pivot/available-norms/", "reconciliation/missing-boe/", "reconciliation/duplicate-boes/",
    "masters/companies/?page_size=25", "masters/hs-codes/?page_size=25", "masters/item-names/?page_size=25", "masters/activity-logs/?limit=100",
    "auth/users/",
]

class Timeout(Exception):
    pass

def _alarm(*_):
    raise Timeout()

signal.signal(signal.SIGALRM, _alarm)
# In-process force_authenticate as an existing active superuser: no password, no login, no writes (demo user may be absent after a DB re-sync).
user = get_user_model().objects.filter(is_superuser=True, is_active=True).order_by("id").first()
assert user is not None, "no active superuser in this DB"
client = APIClient()
client.force_authenticate(user)
rows = []
for path in ENDPOINTS:
    row = {"path": path}
    for label in ("cold", "warm"):
        signal.alarm(LIMIT_S)
        t0 = time.perf_counter()
        try:
            with CaptureQueriesContext(connection) as q:
                r = client.get("/api/" + path, HTTP_HOST="localhost")
            ms = (time.perf_counter() - t0) * 1000
            db = sum(float(x["time"]) for x in q.captured_queries) * 1000
            row[label] = {"status": r.status_code, "ms": round(ms), "queries": len(q), "db_ms": round(db), "kb": round(len(r.content) / 1024)}
        except Timeout:
            row[label] = {"status": "TIMEOUT", "ms": LIMIT_S * 1000}
            break
        except Exception as e:  # noqa: BLE001
            row[label] = {"status": "ERR", "err": repr(e)[:100]}
            break
        finally:
            signal.alarm(0)
    rows.append(row)
    c, w = row.get("cold", {}), row.get("warm", {})
    print(f"PERF {path[:62]:62} cold {c.get('status')} {c.get('ms')}ms q={c.get('queries')} db={c.get('db_ms')}ms {c.get('kb')}KB | warm {w.get('ms')}ms q={w.get('queries')}", flush=True)
json.dump(rows, open("docs/master-transformation/api-perf-results.json", "w"), indent=1)
print("PERF_DONE", len(rows))
