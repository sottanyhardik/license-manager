# License Manager Implementation Roadmap

**Created:** 2026-12-19  
**Approach:** Evidence-first, incremental, backward-compatible.

## Product objective

Evolve License Manager into a secure multi-user trade and licence intelligence platform that can ingest and understand documents, classify schemes, suggest product/HSN/SION mappings, reconcile import/export records, and learn from reviewed corrections.

## Phase 0 — Baseline and architecture discovery

- Complete repository/module inventory and source-level dependency map.
- Trace auth, organization/entity boundaries, APIs and background tasks.
- Inventory migrations, database constraints and current test coverage.
- Establish frontend/backend baseline test results.
- Build a labelled sample corpus for document and mapping evaluation.
- Record risks and decisions before schema changes.

**Exit:** Architecture and business-rule maps are backed by source references and executable baseline tests.

## Phase 1 — Critical correctness and data integrity

- Trace licence debit, CIF, FOB, quantity and balance calculations.
- Verify BOE/invoice matching and duplicate handling.
- Add regression tests for edge cases, concurrency and reversals.
- Verify transaction boundaries, idempotency and audit history.
- Fix reproduced P0/P1 issues before adding automation.

**Exit:** Critical business invariants have tests and no unresolved P0 defect.

## Phase 2 — Multi-user and multi-entity foundation

- Define organization and business-entity ownership boundaries.
- Implement role-based permissions at API, service and queryset layers.
- Add audit attribution and safe concurrent-update handling.
- Test cross-user and cross-entity access denial.
- Preserve existing data ownership through reviewed migrations.

**Exit:** Tenant isolation and role permissions are enforced and tested end-to-end.

## Phase 3 — Document intelligence

- Validate and retain source PDFs.
- Extract embedded text; use OCR for scanned pages.
- Classify document and incentive scheme.
- Extract licence identifiers, dates, values, parties, items, quantities, units and codes.
- Attach page/region evidence and confidence to extracted fields.
- Route ambiguous or low-quality results to review.

**Exit:** Extraction evaluated against a labelled corpus with field-level precision/recall and traceable evidence.

## Phase 4 — AI-assisted mapping brain

Pipeline:

`RAW DESCRIPTION -> NORMALIZE -> RULES/MASTER DATA -> SEMANTIC CANDIDATES -> VALIDATE -> REVIEW/AUTO-APPROVE -> VERSIONED KNOWLEDGE`

- Maintain canonical product concepts, aliases, abbreviations and attributes.
- Link HSN and SION/norm references to authoritative source/version.
- Use deterministic rules first and AI semantic matching as a candidate generator.
- Store raw and normalized descriptions, candidates, confidence, evidence, rule/model version and reviewer.
- Learn from approved corrections through versioned examples/rules.
- Evaluate against a held-out labelled set and monitor false-positive rates.

**Safety:** Confidence thresholds are configurable triage policies, not proof of legal/customs correctness. Automatic approval is allowed only for validated, low-risk cases with deterministic checks; ambiguous or consequential mappings require review.

**Exit:** Measured mapping quality, full provenance, reversible approvals and no silent overwrites.

## Phase 5 — Licence intelligence

- Support DFIA, MEIS, SEIS, OTHER and UNKNOWN classification.
- Extract structured licence details and item entitlements.
- Validate dates, values, quantities, norms and balances.
- Preserve unknown/unsupported formats for review.
- Link each extracted field to source evidence.

**Exit:** Scheme-specific validation and regression fixtures pass.

## Phase 6 — Reconciliation engine

- Reconcile licences, BOEs, invoices and shipping bills.
- Match by identifiers, product/HSN, quantities, units and values.
- Explain match scores and mismatch reasons.
- Detect duplicates, missing references, over-utilization and negative balances.
- Keep AI suggestions separate from posted/approved records.

**Exit:** Deterministic calculations, explainable exceptions and reviewed correction workflow.

## Phase 7 — Workflow automation

- Automate validated ingestion, parsing and reconciliation queues.
- Enforce task idempotency, retry limits/backoff and observable failures.
- Preserve the configured single-active sequential PDF-fetch behavior.
- Enqueue parsing only after PDF validation.
- Add queue health, stuck-task detection and operator recovery controls.

**Exit:** Failure/retry/recovery tests pass and no duplicate processing.

## Phase 8 — Frontend operations experience

- Executive and operational dashboards.
- Licence/document registries.
- Mapping review and master-data management.
- Reconciliation and exception workbench.
- User/entity administration and audit history.
- Clear loading, empty, error and permission-denied states.

**Exit:** Core workflows work against real APIs and pass unit, type, lint, build and browser smoke tests.

## Phase 9 — Production readiness

- Security review, permission matrix and threat model.
- Performance profiling and database index review.
- Observability for API, queues, parsing and reconciliation.
- Backup/restore and migration rehearsal.
- Accessibility and browser compatibility checks.
- Operational runbooks and release rollback plan.

**Exit:** Production readiness review signed off; no destructive rollout without backup and explicit approval.

## Global engineering rules

- Inspect before changing; write regression tests before fixes.
- Prefer existing domain services over duplicate implementations.
- Keep business mappings versioned and data-driven.
- Preserve source documents, audit trails and historical approvals.
- Use database transactions and idempotency for consequential operations.
- Never treat AI output as authoritative customs or financial truth.
- No payment fetching or payment-status features in the UDIN/document library.
- No bulk production processing or destructive migrations without explicit authorization.
