# Unified Planning + Mapping engine — architecture decision (Sprint 1)

Status: in progress. Audit date 2026-12-21, branch `feature/v5`. Scope chosen by owner: full spec, phased.

## Audit findings that change the spec
- **No Runtime Mapping Dictionary model.** Confirmed-mapping reuse already exists as four stores with a code-fixed
  precedence: row override (`ImportItemNameOverride`) > norm approval (`NormImportApproval`) > Description+HSN approval
  (`ImportItemMappingApproval`) > description mapping (`ImportDescriptionMapping`). Auto-apply is signal-driven.
  Rule auto-link stays OFF (`RULE_AUTO_LINK`); fuzzy matches never auto-apply. Decision: do NOT add a fifth store.
- **Dev-only gating:** only the dictionary stats endpoint is gated, via `settings.IS_PRODUCTION` (no `APP_ENV`).
  Production consumes the existing stores, so the spec's "production must not consume" is NOT applied (would break live
  mapping). New mutation APIs reuse `IS_PRODUCTION`.
- **Item Pivot** shares canonical identity (`load_source_identities`) with planning, but product group/HSN/SION
  (`classify_product`) is pivot-only, and its cache fingerprint omits `c969_product_classifier.py`, `product_norm_guard.py`
  and DB rules.
- **Save** never triggered a replan. (Rule versioning and the `effective_from` gate were later removed by `268fe4ea`, so the earlier `effective_from` edit bug is moot.)
- No "Preview Impact" button exists; only a message string in `frontend/.../normConfig.ts:334`.

## Contracts
1. Rule registry = `SionPlanningRule` (+ rows, profile, actions). No second rule model.
2. Classification facade (read-only, planned): resolves in the precedence above, returns canonical item, product group,
   source, provenance, conflict flag. Planning and Item Pivot call it.
3. Save = apply: rule save queues a durable SION replan via `request_license_replan` + `replan_sion_batch`.
   Gated by `settings.PLANNING_RULE_SAVE_APPLIES` (default False) until the owner authorises live replans.

## Ownership
Rule/save hook: `api/views/sion_planning_rule.py`. Facade: new `services/classification_facade.py`.
Pivot: `item_pivot_service.py`, `core/cache_signals.py`. Frontend: `frontend/src/pages/planning/`.

## Done / next
Done: save->replan hook (flagged off); classification facade (`classification_facade.py`) with Item Pivot product group routed
through it; `ItemPivotSnapshot` (migration `license/0088`, applied on local dev) refreshed after SION replan batches and
global runs, `GET item-pivot/snapshot/`, Planning Overview panel ("Snapshot, not live").
Audit (cif-balance-auditor): APPROVE WITH FIXES; F2/F3 fixed. Open: F4a-c (keep `PLANNING_RULE_SAVE_APPLIES` off until a licence-wide
pending replan is no longer narrowed by a SION request, and the fan-out moves to Celery); F3b/F5 low.
Next: pivot cache fingerprint + rule-save invalidation; frontend save-applies UX and selection strategies.
