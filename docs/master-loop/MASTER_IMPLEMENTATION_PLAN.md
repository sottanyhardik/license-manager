# MASTER IMPLEMENTATION PLAN (Phase 0 output — nothing below is implemented yet)

Principle: reuse the existing mapping/planning/pivot stack; add only what is MISSING (see MASTER_AUDIT.md). Each phase ends with
its own tests and a short report. Owner decisions (section 1) gate the phases that need them; work not gated proceeds.

## 1. Owner decisions required before gated phases (ask once, as a batch)
| ID | Decision | Blocks |
|---|---|---|
| D1 | Reverse or keep the 2026-12-23 "no AI/agent platform" decision? Default: keep local MiniLM/LogReg advisory only, deterministic learning. | P3 AI step |
| D2 | Confirm authorisation to automate DGFT/ICEGATE via credentials; CAPTCHA/OTP/MFA are human hand-off only. | P1 |
| D3 | Approve new dependencies: Playwright (+Chromium) and `cryptography`; name the key source (env / secret manager). | P1 |
| D4 | E132: close legacy $7.00 vs active $5.50 cheese rate; confirm Rule 81 definition. | P4 E132 sign-off |
| D5 | Confidence bands: **DECIDED 2026-12-29 — keep 95/90/80** (equivalent to 95 / 80-94 / <80). | P3 (unblocked) |
| D6 | Alias learning guard: require review before a correction is reused as a 100% alias? | P3 |

## 2. Phases
| Phase | Scope | Depends on | Gate / done when |
|---|---|---|---|
| P0 | Discovery docs (this folder) | — | DONE (docs only; no tests, none needed) |
| P0b | **Verified baseline**: run `scripts/dev/quality-gate.sh backend` and `frontend` once, record real counts/exit codes, separate pre-existing failures | — | Baseline recorded in tracker |
| P1a | `SourceDocument` registry (sha256, source URL, fetched_at, dedupe) wired to BOE + licence ingestion; migration reversible | P0b | tests: dedupe, idempotency |
| P1b | `apps/automation`: `AutomationJob/Event`, state machine, bounded retry/backoff, DLQ state, pause/resume/cancel, NEEDS_HUMAN hand-off | P1a | tests; no secrets in logs |
| P1c | Credential vault + encrypted `PortalCredential`; `BrowserSession` metadata | D2, D3 | security tests (no plaintext, no log leakage) |
| P1d | Browser worker (single headless Chromium, resource blocking, HTTP-first) on its own low-concurrency queue | P1b, P1c, D3 | measured RAM/CPU before vs after |
| P2 | Extraction: licence category classifier (UNKNOWN stays UNKNOWN), OCR fallback for BOE, normalisation, duplicate detection | P1a | fixtures; no fabricated fields |
| P3a | Mapping engine: no new store; confidence/evidence already on every suggestion; **DONE:** bands exposed as data (`band_policy()` in `/matching/`). Not configurable (D5 keep). UI display is P5. | D5 (decided) | existing mapping tests green |
| P3b | Learning guard on alias reuse (D6) + provenance | D6 | tests: wrong correction can be revoked, no entrenchment |
| P3c | AI-assisted step only if D1 reverses; otherwise keep advisory MiniLM | D1 | owner approval |
| P4 | Planning: add rule-version snapshot to plan provenance (additive); explanation per allocation; E132 regression pins | D4 | E132 tests + cif-balance-auditor |
| P5 | Verification Queue + Automation Dashboard UI on existing APIs (additive fields): confidence, evidence, "needs verification"/"planning failed" filters, bulk approve >=high band | P3a | vitest + Playwright for new screens |
| P6 | Master loop: event-driven Celery chain, idempotent per source record, resumable | P1b, P2, P3, P4 | integration test end-to-end on fixtures |
| P7 | Reconciliation hooks + reports on the loop output | P6 | reconciliation tests |
| P8 | Performance measurement (RAM, CPU, query counts, job duration) and QA/security report | all | numbers recorded, no unmeasured claims |

## 3. Rules for every phase
- Targeted tests first, area gate once per integration, full gate once at the end; real counts and exit codes only.
- CIF/balance/permission/API-contract changes: characterization test first, `cif-balance-auditor` review, explicit BUSINESS-RULE CHANGE note.
- Migrations: one concern each, reversible where practical, `makemigrations --check` clean.
- No push, deploy, remote DB, secrets read, or dependency add without the owner.

## 4. Acceptance mapping (prompt section 18)
Credentials (P1c) · Browser automation (P1d) · Session reuse (P1c/d) · Portal data stored (P1a/d) · Classification/extraction (P2) · Historical matching
(exists; P3a evidence) · Mapping reuses approvals (exists) · Unmapped identified (exists; P5 UI) · Auto planning (exists; P6 trigger) · E132 preserved (P4) ·
CIF FC correct (exists; characterization) · Pivot fields (P5) · Corrections update master (exists; P3b guard) · Replan after correction (exists) ·
Duplicate prevention (P1a/P6) · Reconciliation (exists; P7) · Audit complete (P1b + unify read view) · Security tests (P1c/P8) · Performance measured (P8) ·
Regression green (P0b + each phase) · End-to-end demo (P6).
