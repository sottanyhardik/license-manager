# RISK REGISTER (Phase 0)

| ID | Risk | Severity | Source | Mitigation / owner gate |
|---|---|---|---|---|
| R1 | Prompt asks for AI-assisted mapping; decision 2026-12-23 **rejects** an AI/agent platform (no anthropic/openai dependency) | High | mapping audit | D1: owner decides. Default: keep existing local MiniLM/LogReg, advisory only. |
| R2 | Portal automation (DGFT/ICEGATE) may conflict with portal terms; CAPTCHA/OTP/MFA must never be bypassed | High | prompt rule 8 | D2: owner confirms authorisation; hand-off only; stop on repeated failures. |
| R3 | Credential storage needs encryption + key management; none exists; new dependency (cryptography) | High | infra audit | D3: approve dependency and key source; never log/commit secrets. |
| R4 | Playwright is a new dependency + browser binary on a 4 GB server | Medium | infra audit | D3: approval; single browser, measured RAM before/after. |
| R5 | Auto-mapping changes plan content (item_key in rule context) and triggers replan; recursion / double planning | High | mapping audit | Reuse `MappingChange`/replan coalescing; idempotent steps; cif-balance-auditor review. |
| R6 | Learning loop entrenches errors: a correction becomes a 100% alias, no decay | High | mapping audit | Alias provenance + review gate; no auto-approve from AI. |
| R7 | E132 drift: legacy $7.00 vs active $5.50 cheese rate can coexist; Rule 81 unverified; migration never updates existing rule | High | mapping audit | D4: owner decides; no silent replacement; pin with `test_e132_cheese_rate_switch.py`. |
| R8 | Many parallel planners/stores give different results; `PLANNING_RULE_SAVE_APPLIES` gated off (F4a-c open) | Medium | mapping audit | No new engine; route through canonical service; retire legacy only with owner approval. |
| R9 | ~~Confidence bands differ from prompt~~ CLOSED 2026-12-29: owner kept the current bands (95 HIGH / 90 STRONG / 80 REVIEW); they already equal 95 / 80-94 / <80 in effect | Low | mapping audit | `band_policy()` now exposes them to the UI. |
| R10 | SionPlanningRule edited in place, no versioning: plans not replayable | Medium | planning audit | Add rule version snapshot in plan provenance (additive). |
| R11 | Baseline gates red (backend ruff F401, recorded failures, Playwright 52 failed) | Medium | QA audit | Establish a verified baseline before any change; do not weaken tests. |
| R12 | No dead-letter queue; retries only on OperationalError | Medium | infra audit | Automation job states + bounded retry + DLQ state. |
| R13 | Source documents have no hash/URL/timestamp -> duplicate downloads | Medium | infra audit | `SourceDocument` registry with unique (source, sha256). |
| R14 | Data mappings applied earlier in this session (E1/E5/E126/... Item Names, parents) are unreviewed by cif-balance-auditor | Medium | session log | Run audit before relying on pivot figures; see docs/master-loop note in tracker. |
| R15 | Shared working tree with other sessions (untracked `backend/pc_to_dwp.py`, staged files seen earlier) | Low | git | Commit only owned paths; never `git add -A`. |
