# Agent platform — design proposal (NOT approved, nothing built)

Status: **proposed** · 2026-12-23 · branch `feature/v5` · owner decision needed before any code.
Source: owner's master prompt, Parts 4–8 (multi-user agent system, specialist agents, Agent Control Center).
Scope rule (`CLAUDE.md` §2a): no code, dependency or infrastructure until the owner approves the options below.

## 1. What exists today (verified in the repo)

| Area | Fact |
|---|---|
| Auth / roles | Django users; roles are Django `Group`s listed in `ROLE_CODES` (`apps/accounts/views/user_management.py`): `USER_MANAGER`, `LICENSE_MANAGER/VIEWER`, `ALLOTMENT_*`, `BOE_*`, `TRADE_*`, `ACCOUNTS_VIEWER/MANAGER/APPROVER`, `REPORT_VIEWER` … Permission classes in `apps/accounts/permissions.py` are part of the API contract. |
| Async | Celery + Redis (`CELERY_BROKER_URL`, JSON serialiser, `CELERY_TASK_ROUTES`). Durable job pattern already exists: `GlobalPlanningJob` / `GlobalPlanningJobItem` (heartbeat, stale detection, resume). |
| Audit | `ProductIntelAuditEvent`, `MappingChange`, `*RecoveryAudit`, `AuditModel` (created/modified by). |
| LLM use | **None in the product.** No `anthropic`/`openai` dependency in `backend/`. |
| "Agents" today | Only the Claude Code developer roster in `.claude/agents/` (cif-balance-auditor, dgft-dfia-rules-auditor, …). They run in the developer's IDE session, not inside the application. |
| Frontend | React 19 SPA, shadcn, TanStack Query; routes gated by role. |

Consequence: the prompt's "specialist agents" map **1:1 onto roles that already exist as `.claude/agents/*.md` briefs**. What does not exist is any in-app runtime for them.

## 2. Decision to make first: what is an "agent" inside the product?

| Option | What it is | New dependency | Risk |
|---|---|---|---|
| **A. Deterministic "agents" (recommended first step)** | Named, permissioned *workflows* over existing services: e.g. Planning Agent = preview planning + conflict report; CIF Auditor = recompute balances and flag over-allocation; Reconciliation Agent = BOE/invoice matcher. Python code, no LLM. Queued on Celery, logged, approval-gated. | none | low; fully testable and reproducible |
| B. LLM-backed agents | Same workflows plus an LLM (Anthropic API) that reads results, explains and proposes changes via a **tool allow-list** (read-only tools by default). | `anthropic` SDK, API key management, cost controls | data leaves the system; non-deterministic; prompt-injection through licence text/BOE descriptions |
| C. Embed Claude Code agents | Run the developer roster against production data. | — | **Rejected**: developer tooling, unbounded permissions, no tenant isolation. |

Proposal: build **A**; make B an opt-in per-agent `runner` behind the same interface, only after A is in use and the owner approves the data-handling policy.

## 3. Architecture (extends existing apps; one new Django app `agents`)

```
agents/
  models:   AgentDefinition, AgentSession, AgentTask, AgentTaskEvent, AgentApproval, AgentMessage
  registry: code-registered agents (key, label, required_role, tools, runner, timeout)
  runner:   Celery task `run_agent_task(task_id)`  (heartbeat + stale reaper, like GlobalPlanningJob)
  api:      DRF viewsets (tasks, approvals, sessions, events) + SSE/poll for live status
```

- **Registry, not DB-defined code.** An agent is a Python class registered at import (`key`, `required_role`, `allowed_tools`, `side_effect_level`). `AgentDefinition` rows only hold enable/disable, timeout and rate limits, so behaviour cannot be changed from the UI.
- **Tools** are thin wrappers over existing services (`plan_preview`, `balance_report`, `boe_match`, …) with a declared `side_effect_level`: `READ`, `PROPOSE` (writes a proposal row only), `WRITE` (needs approval), `FORBIDDEN` (never exposed: Plan All, migrations, deletes, permission changes, DGFT submit).
- **Orchestrator (Supervisor Agent)** = a Celery chord/DAG of `AgentTask`s with `depends_on`; it delegates, collects structured outputs (JSON schema per agent) and raises an `AgentApproval` when a task proposes a `WRITE`. No agent can approve its own proposal; the approver must hold a role listed on the approval and differ from the requester.
- **Inter-agent communication** = rows in `AgentMessage` (task → task, structured payload), never shared memory; everything is auditable.
- **Failure handling:** per-task timeout, bounded retries with backoff, idempotency key per `(user, agent, input hash)`, heartbeat + stale-task reaper (reuse the `mark_stale_jobs_interrupted` pattern), safe stop = cooperative cancel flag checked between steps.

## 4. Multi-user isolation and roles

The prompt's roles (Super Admin, Admin, Manager, Operator, Auditor) **do not match the existing role model** (domain roles such as `LICENSE_MANAGER`). Proposal: do **not** add a parallel role system; map them onto the existing groups and add three agent-specific groups:

| Prompt role | Mapping |
|---|---|
| Super Admin | Django superuser (unchanged) |
| Admin | `USER_MANAGER` + new `AGENT_ADMIN` (enable/disable agents, view all activity) |
| Manager | domain `*_MANAGER` roles + new `AGENT_APPROVER` (approve proposals within their domain) |
| Operator | domain `*_VIEWER`/`*_MANAGER` + new `AGENT_USER` (create tasks) |
| Auditor | `REPORT_VIEWER` + new `AGENT_AUDITOR` (read-only over all activity, cannot run tasks) |

- Every `AgentSession`, `AgentTask`, `AgentTaskEvent` carries `owner` (FK user). Querysets are filtered by owner unless the caller holds `AGENT_ADMIN`/`AGENT_AUDITOR`; there is **no** cross-user read path for private conversation history.
- An agent runs **with its owner's effective permissions** (never more): its tools call services with the owner's permission check, so a Viewer cannot obtain data through an agent that they cannot see in the UI.
- "Shared company-level knowledge" = a read-only `AgentKnowledge` table (curated rules/decisions, e.g. `docs/decisions/*`), writable only by `AGENT_ADMIN`; org/company scoping follows the existing company FK pattern. Concurrency: one active task per `(agent, target licence/norm)` via a DB lock row (`select_for_update`), same as the planning job lock.
- Audit log: append-only `AgentTaskEvent` (who, which agent, tool, inputs hash, outcome, approver). No delete API.

## 5. Specialist agents — realistic first set

From the 10 in the prompt, only those with a deterministic backing service today are proposed for phase 1:

1. **CIF Balance Auditor** — recompute and compare (`LicenseBalanceCalculator`, ledger builder); output: discrepancies, over-allocation. READ.
2. **Planning Agent** — `plan_sion(..., persist=False)` previews, missing-allocation and mapping-conflict reports (what I did by hand this session). PROPOSE only; **never starts Plan All**.
3. **Reconciliation Agent** — BOE ↔ allotment ↔ invoice checks (`apps/reconciliation`). READ/PROPOSE.
4. **QA / Database / Security / Developer agents** — **not** product features: they are development-time tools already served by `.claude/agents/`. Recommend keeping them out of the application.
5. **Licence Intelligence** (DFIA/MEIS/SEIS extraction) — depends on `dfia_parser`; phase 2.
6. **DGFT Automation Agent** — **not recommended in-app**: browser automation against an authenticated government portal with consequential submissions. If ever built: separate service, human-in-the-loop for every submit, owner-approved scope. Out of this proposal.
7. **Supervisor** — the orchestrator in §3, not a separate "AI".

## 6. Approval gates (hard rules, enforced in code, covered by tests)

Never executable by an agent, regardless of role: Plan All / global replan, migrations, deletes or bulk updates, changing planning rules (business rules), changing users/permissions, DGFT submissions. These exist only as `FORBIDDEN` tools. `WRITE` tools require an `AgentApproval` by a different user holding `AGENT_APPROVER`, store the exact payload approved, and execute that payload only (no re-planning after approval).

## 7. Agent Control Center (frontend)

New route `/agents` (gated by `AGENT_USER`+): tabs **Tasks** (running/completed/failed, dependencies), **Approvals** (review diff/proposal → approve/reject), **Agents** (enabled/idle/busy; start/pause only for `AGENT_ADMIN`), **Activity** (event log, per-user for admins/auditors), **Usage** (task counts/durations; token usage only when option B exists). Reuse `DataTable`, shadcn, TanStack Query polling (SSE only if polling proves insufficient).

## 8. Phased plan (each phase ends in tests + owner sign-off)

| Phase | Deliverable | Tests |
|---|---|---|
| 0 | This decision approved; role mapping and tool allow-list agreed | — |
| 1 | `agents` app: models, registry, runner, event log, owner isolation, approval model | isolation (user A cannot read B), permission inheritance, forbidden-tool test, idempotency, stale-task reaper |
| 2 | CIF Balance Auditor + Planning (preview) + Reconciliation agents; Supervisor DAG | agent output schemas; no writes; deterministic fixtures |
| 3 | Control Center UI | vitest + Playwright for task → approval flow |
| 4 (optional, needs separate approval) | LLM runner (option B) | prompt-injection tests, tool allow-list, cost caps |

## 9. Risks and open questions for the owner

1. **Option A vs B** — are LLM-backed agents wanted, given licence/BOE data would be sent to an external API? (No dependency is added until you decide.)
2. **Role mapping** (§4) — accept mapping onto existing groups, or do you want separate agent roles?
3. **Scope** — drop QA/Database/Security/Developer agents from the product (keep them as dev tooling)? Drop DGFT automation from this project?
4. **Business data in prompts** — if B: which fields may leave the system (PII, party names, rates)?
5. **Cost/ownership** — the platform is a new subsystem to maintain (≈ 6 models, 1 Celery task family, 1 UI section); confirm it is wanted before the ERP/accounting backlog.

No code, migration, dependency or Plan All has been touched for this proposal.
