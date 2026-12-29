# ARCHITECTURE — current state and target mapping (Phase 0)

## Current (verified by audit)
Django 6 / DRF modular monolith (`backend/apps/*`), Postgres, Redis + Celery (queues `celery`, `matching`), React SPA,
master-data-service. Mapping/planning/pivot logic lives in `apps/license/services` (see MASTER_AUDIT.md).

```
Source PDFs/portal --> parsers (dfia_pdf, boe_pdf) --> LicenseDetails / ImportItems / BOE
ImportItems --> mapping stores (override > norm approval > description+HSN approval > description mapping)
           --> product_matching (suggest/decide, bands 95/90/80) --> ProductMatchDecision + aliases
Mapped items --> canonical_planning_service (DB rules) --> LicenseItemPlan (+provenance)
Plans/BOE/allotments --> item_pivot_service / item_report --> React Item Pivot / Mapping workspace
MappingChange --> LicenseReplanRequest --> replan (Celery)
```

## Logical-model reuse map (prompt section 11 -> repo)
| Logical model | Reuse | New? |
|---|---|---|
| ItemMaster | `core.ItemNameModel` (+ norm memberships) | no |
| MappingMaster / MappingApproval | the four mapping stores + `ProductMatchDecision` | **no fifth store** (decision on record) |
| MappingEvidence | `ProductMatchSuggestion`, decision `history`, `MappingChange` snapshots | extend only |
| SIONRule / PlanningRun / PlanningAllocation | `SionPlanningRule`, `SionPlanningRun`, `LicenseItemPlan` | rule versioning (gap) |
| VerificationQueue | `pending_rows` / mapping workspace queues | UI + filters only |
| AuditLog | `ProductIntelAuditEvent`, `MappingChange` | unify read view, not tables |
| ReconciliationRecord | `apps/reconciliation` | no |
| LicenseRegistry / BOERegistry / InvoiceRegistry | `LicenseDetailsModel`, `BillOfEntryModel`, trade invoices | no |
| **PortalCredential** | none | **new** (encrypted; needs owner decision + dependency approval) |
| **BrowserSession** | none | **new** (metadata only; no cookies in DB logs) |
| **AutomationJob / AutomationEvent** | none (`apps/tasks.Task` is a to-do) | **new** |
| **SourceDocument** | partial (`boe_pdf_copy`, licence documents) | **new** registry: sha256, source URL, fetched_at, dedupe |

## Target additions (all gated; see MASTER_IMPLEMENTATION_PLAN.md)
1. **Automation service** (new app `apps/automation`): job state machine (PENDING/RUNNING/NEEDS_HUMAN/FAILED/DONE), bounded retries
   with backoff, dead-letter state, pause/resume/cancel, human hand-off object for CAPTCHA/OTP/MFA (never bypassed).
2. **Credential vault**: field-level encryption, key from environment/secret manager (never in repo or DB), no plaintext in logs.
3. **Browser worker**: single reusable headless Chromium, resource blocking, HTTP-first where officially supported, dedicated low-concurrency queue.
4. **SourceDocument registry** shared by BOE and licence ingestion; idempotency via (source, sha256).
5. **Master loop = event-driven Celery chain** (discover -> fetch -> normalise -> match -> map -> plan -> verify -> learn -> reconcile -> report),
   each step idempotent, keyed by source record, resumable; no long-running loop process.
6. **Verification queue UI**: confidence + evidence + filters on the existing mapping workspace and Item Pivot (frontend only on existing APIs, additive fields).
7. **Learning guard**: corrections stay deterministic approvals/aliases; add provenance + review before an alias is reused at 100%.

## Constraints that shape the design
- Business rules in `.claude/rules/business-rules.md` and approved decisions override suggestions; CIF/balance math is not touched.
- No new dependency without owner approval (Playwright, cryptography).
- Mapping changes trigger replans (`MappingChange` -> `LicenseReplanRequest`); automation must not create recursion or double planning.
- Server budget 4 vCPU / 4 GB: one browser, bounded workers.
