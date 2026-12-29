"""Measure the automation paths on the CURRENT database (read-only; the one write is rolled back).

    cd backend && .venv/bin/python manage.py shell -c "exec(open('../scripts/dev/perf/measure_automation.py').read())"

Reports wall time, DB queries, process CPU time and peak RSS per section. Peak RSS is process-wide and monotonic (macOS: bytes).
"""
import resource
import statistics
import sys
import time
from types import SimpleNamespace

from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from apps.accounts.models import User
from apps.automation.services import reports
from apps.automation.steps import licence as steps
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel

DIV = 1024 * 1024 if sys.platform == "darwin" else 1024  # ru_maxrss: bytes on macOS, KiB on Linux
rows = []


def measure(label, fn, repeat=1):
    times, qs, cpu = [], 0, []
    for _ in range(repeat):
        before = resource.getrusage(resource.RUSAGE_SELF)
        with CaptureQueriesContext(connection) as ctx:
            t0 = time.perf_counter(); fn(); dt = time.perf_counter() - t0
        after = resource.getrusage(resource.RUSAGE_SELF)
        times.append(dt); qs = len(ctx); cpu.append((after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime))
    rows.append((label, f"{statistics.median(times) * 1000:.0f}", qs, f"{statistics.median(cpu) * 1000:.0f}", f"{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / DIV:.0f}"))


# 1) licence pipeline steps on a small / medium / large licence (read-only steps called directly)
sizes = sorted(((LicenseImportItemsModel.objects.filter(license_id=pk).count(), pk) for pk in
                LicenseDetailsModel.objects.filter(flags__is_active=True).values_list("pk", flat=True)[:400]))
sizes = [x for x in sizes if x[0] > 0]
for name, (n, pk) in (("small", sizes[0]), ("median", sizes[len(sizes) // 2]), ("largest of first 400", sizes[-1])):
    job = SimpleNamespace(payload={"license_id": pk}, pk=0)
    for step in (steps.snapshot, steps.verify, steps.reconcile):
        measure(f"{step.__name__} · {name} licence ({n} import lines)", lambda s=step: s(job), repeat=3)

# 2) read APIs
from rest_framework.test import APIClient  # noqa: E402

client = APIClient(); client.force_authenticate(User.objects.get(pk=2))
measure("GET automation/dashboard/", lambda: client.get("/api/automation/dashboard/", HTTP_HOST="localhost"), repeat=5)
measure("pipeline_summary()", reports.pipeline_summary, repeat=5)
measure("exceptions_csv()", reports.exceptions_csv, repeat=5)
for sion in ("E1", "E5", "E126"):
    measure(f"GET item-pivot/matching/ (SION {sion}, active)", lambda s=sion: client.get(
        "/api/item-pivot/matching/", {"sion_norm": s, "license_status": "active", "min_balance": -1000000000}, HTTP_HOST="localhost"))

# 3) source-document registration of a 5 MB file (hash + insert), rolled back
from apps.core.models import SourceDocument  # noqa: E402
from apps.core.services.source_documents import register_document  # noqa: E402

blob = b"%PDF-1.4\n" + bytes(range(256)) * 20_000
with transaction.atomic():
    measure(f"register_document ({len(blob) / 1e6:.1f} MB)", lambda: register_document(blob, source=SourceDocument.UPLOAD, kind=SourceDocument.OTHER, filename="perf.pdf"))
    transaction.set_rollback(True)

print("| Section | ms (median) | DB queries | CPU ms | peak RSS MB (process) |")
print("|---|---|---|---|---|")
for r in rows:
    print("| " + " | ".join(str(x) for x in r) + " |")
