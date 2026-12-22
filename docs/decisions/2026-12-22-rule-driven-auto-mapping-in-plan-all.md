# Rule-driven product auto-mapping inside Plan All (DESIGN — not implemented)

Status: PROPOSED · 2026-12-22 · Owner decision recorded: **reverses** the 2026-11-19 policy
"rule-based Item Name auto-linking is off (`item_matcher.RULE_AUTO_LINK = False`); mappings are applied by the
owner through the Mapping UI". Business-rule / data-write change → needs `cif-balance-auditor` review before code.

## 1. Findings that motivate it (A3627 = SION norm id 17, 226 licences, 1,230 import items)
- Planning already persists correctly: engine dry-run 78 lines == 78 saved (0 missing, 0 duplicate).
- Planning matches by **rule expression on the import-item description** (`sion_rule_engine._item_context`), independent
  of the Item Name link. The link (`LicenseImportItemsModel.items`, M2M) drives **Item Pivot columns, Product Mapping
  and the "Unmapped Item" rows** (840 of 1,230 linked today). Auto-mapping therefore changes display and
  reconciliation, and — through `MappingChange` → replan — plan content when the rule's Item Name differs from the
  current link (`item_key` is part of the rule context).
- Rule → product: `SionPlanningRule.import_item` (an `ItemNameModel`), or the rows of a Split-by-Unit-Value /
  Split-by-Percent rule (`SionPlanningUnitValueRow.import_item`, `SionPlanningPercentageRow.import_item`, group members).

Builds on `2026-12-21-unified-planning-mapping-engine.md`: no fifth mapping store is added. The existing code-fixed
precedence stays: row override (`ImportItemNameOverride`) > norm approval (`NormImportApproval`) > Description+HSN approval
(`ImportItemMappingApproval`) > description mapping (`ImportDescriptionMapping`). Job-created links are written only into the
Description+HSN store, so they can never outrank a row override or a norm approval. Note the classification facade
(`classification_facade.py`) already resolves this precedence read-only; the matcher below should call it for "is this record
already decided?" instead of re-implementing the checks. `PLANNING_RULE_SAVE_APPLIES` (save → replan) stays a separate flag.

## 2. Proposed behaviour
A new step **before** the existing per-licence replan, run inside `global_planning` (Plan All, Plan Active, norm-scoped):
1. For each licence in scope load its import items (bulk, no N+1).
2. Evaluate the norm's active rules in priority order with the *existing* matcher (same semantics as planning; no second
   engine). First matching rule wins; the winning rule's Item Name(s) are the target.
3. Group by (normalised description, HSN) — the identity already used by `import_item_approval` — and apply through the
   **existing** `import_item_approval.approve(...)` path with a new source value (`PLANNING_RULE`), so versioning,
   `MappingChange`, audit trail, HSN/SION "Not verified" policy and replan propagation are reused, not re-implemented.
4. Never touch: records with an active `USER_APPROVED` / `USER_APPROVED_CLEAR` approval from a human source, records with an
   `ImportItemNameOverride`, or records whose link already equals the target (idempotent, no new version).
5. Owner decision 2026-12-22 (later): an unprotected identity whose link differs from the rule is **overridden** by the rule
   match (counted `overridden`); approvals/overrides stay protected; rejected writes remain `conflicts`.
6. Unmatched items (no rule matches) are counted and listed; no link is created.
7. The mapping step never starts its own replan: it runs first, and the per-licence replan that follows consumes the result
   (suppress the `MappingChange` auto-replan for mappings created by the job to avoid recursion / double planning).

## 3. Counters and verification (partly shipped — see §6)
Per job, derived from the database after the run: licences processed, import items evaluated, matched, newly mapped,
already mapped, conflicts (manual wins), unmatched, plan lines saved, licences with no plan lines, persistence failures.

## 4. Risks and controls
| Risk | Control |
| --- | --- |
| Overwriting a manual decision | Manual/approved sources are skipped by construction; conflicts listed. Test pinned. |
| Rule rename/edit relinks thousands of items | Re-evaluation only on explicit Plan All/save-confirm; changes versioned in `MappingChange`, revertable. |
| Plan content changes via `item_key` | cif-balance-auditor review; characterization test of A3627 plan lines before/after. |
| Recursion (mapping → replan → mapping) | Mapping step is pre-replan only; job-created mappings do not enqueue their own replans. |
| Locks / long transactions | One transaction per (description, HSN) identity as `approve()` already does; batches, retry-safe, idempotent. |
| Production data | Local test DB only until approved; no historical backfill without separate approval. |

## 5. Open questions for the owner (need answers before coding)
1. Mark job-created links with source `PLANNING_RULE` (proposed) so manual approvals always win — confirm.
2. If a human approval disagrees with the rule: report only (proposed) — or flag for review in the Mapping workspace?
3. Run the mapping step only in Plan All / Plan Active / norm-scoped runs (proposed), or also on rule save?
4. Multi-item rules (split / group): link the import item to the **matched row's** Item Name (proposed) or to the group name?
5. Rule 86 (ALUMINIUM OXIDE, ZINC OXIDE, ZIRCONIUM OXIDE) has `max_unit_price = 0.00` — intended?

## 6. Delivery plan
- Shipped 2026-12-22 (no schema change): job persistence verification (`criteria.verification`, per-licence
  `NO_PLAN_LINES` / `PERSISTENCE_NOT_VERIFIED`), norm-scoped Plan All/Active, split-rule item list, post-save replan confirm.
- Next (after §5 answers): mapping step + counters, Product Mapping "source" column, Rules-tab matched/allocated figures,
  A3627 regression test (real data, local test DB), auditor review, then gates.

## 7. Implemented (owner answers 2026-12-22)
Per-licence step in Plan All/Active before the replan: `product_intelligence/rule_auto_mapping.py` (source `PLANNING_RULE`,
migration 0089, choices only). No manual approval needed for lines no human decided. Lines with a human approval, override or
any different link are never changed; identities with a different unprotected link are overridden (`overridden`). Split/group rules
(no single Item Name) are counted as `multi_target` and not mapped yet. Rule balance conditions see 0 in this step.
