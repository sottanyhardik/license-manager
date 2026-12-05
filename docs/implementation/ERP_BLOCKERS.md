# ERP Continuation — Blockers and Decisions

## Active blockers

### BL-ERP-01 — Local checkout is not available in this session
- **Impact:** Cannot inspect uncommitted local files, run tests, migrations, typecheck, lint, build or browser acceptance.
- **Required:** Run next steps on the user's MacBook.
- **Safety:** Do not reset, clean, stash or overwrite the local checkout.

### BL-ERP-02 — Repository snapshot may differ from local checkout
- **Impact:** Remote `develop` source may not include the user's latest local work.
- **Required:** Compare local HEAD and working tree with remote branch before applying documentation or code changes.

### BL-ERP-03 — Single allocation write authority must be verified
- **Evidence:** Existing canonical allocation design document describes multiple allocation paths and historical defects.
- **Required:** Re-audit current source and live routes; establish one authoritative service before adding further allocation writers.

### BL-ERP-04 — Item Report export row-grain mismatch
- **Evidence:** `backend/apps/license/views/item_report.py` documents group merging for Excel while JSON remains one row per raw import item.
- **Impact:** Potential violation of BR-07 and UI/Excel parity.
- **Required:** Verify current call site and affected tests; preserve original-item rows in Excel.

### BL-ERP-05 — Decimal-to-float planning primitive
- **Evidence:** `backend/apps/license/services/planning_allocation.py::quantize_money` returns float.
- **Impact:** Potential precision loss if used in business calculations.
- **Required:** Trace callers; retain Decimal through calculations/persistence; convert only at presentation boundary.

### BL-ERP-06 — BOE–Allotment explicit-link policy not yet proven
- **Impact:** BR-09 and BR-12 require default independence and user-only linking.
- **Required:** Inventory all BOE–Allotment FK/M2M fields, link/unlink APIs, signals, tasks, commands and backfills. Do not confuse invoice–BOE links with BOE–Allotment links.

### BL-ERP-07 — Accounting scope exceeds historical validation evidence
- **Evidence:** Repository accounting validation documents cover purchase/sale/profit-loss checks dated 2026-08-14.
- **Impact:** Does not prove payments, bank reconciliation, suspense reopen, inventory costing, TDS or migration.
- **Required:** Inspect the complete accounting models/services and add requirement-specific tests.

### BL-ERP-08 — Statutory TDS values require verification
- **Impact:** BR-17 requires automatic fixed-rule calculation, but statutory section/rate/threshold values must not be invented.
- **Required:** Accountant verifies configuration and effective dates before activation.

### BL-ERP-09 — GST scope must remain workflow-specific
- **Impact:** BR-16 records no GST for licence-trade workflow only.
- **Required:** Identify exact invoice types and prevent the rule from silently affecting unrelated supplies.

### BL-ERP-10 — Historical migration and rollback are unverified
- **Impact:** BR-23 requires sanitised-data rehearsal, synthetic edge cases and accountant reconciliation.
- **Required:** Use disposable local DB snapshot; prove repeatability and rollback.

## Not authorised

- Remote staging deployment.
- Production deployment or production database writes.
- Destructive migration without backup and explicit approval.
- Automatic historical BOE–Allotment linking.
- Hardcoded statutory TDS rates or generic GST conclusions.
