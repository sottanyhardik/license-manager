# Free-tier technology audit

Date 2026-12-19. Source list: github.com/ripienaar/free-for-dev. Pricing read from each vendor page on this date; re-check before adopting (plans change).
Status: **evaluation only. Nothing here is integrated or operational.** Adopting any item adds a dependency and/or sends data to a third party, which needs owner approval (CLAUDE.md §5).

## 1. Inventory (verified in repo)
| Area | Today |
|---|---|
| Backend | Django/DRF/Celery/Redis 7/Postgres 16 (`backend/requirements.txt`, `docker-compose.yml`) |
| OCR | `pytesseract` + `pdf2image` + `pyzbar` (scanned-PDF fallback) |
| Embeddings | Local CPU `onnxruntime` + `tokenizers` (MiniLM, 384-dim) stored in Postgres `ProductTextEmbedding.vector` (BinaryField) |
| Hosted LLM calls | **None** in the repo (no anthropic/openai client code) |
| Error tracking / tracing / metrics | **None** (no Sentry, OpenTelemetry, Prometheus) |
| CI | One workflow, `.github/workflows/ci.yml` |

## 2. Candidates
| Tool | Free tier (vendor page) | Fit here | Verdict |
|---|---|---|---|
| Langfuse | Cloud Hobby: 50k units/mo, 30 days data, 2 users; self-host free (licence not stated on pricing page) | Traces LLM calls. There are no LLM calls today, so nothing to trace | **Defer** until a hosted LLM is approved |
| Arize Phoenix | Self-host free, all features, Elastic License 2.0 (fine for internal use) | Same as Langfuse; also offers eval datasets/experiments for CI | **Defer**; preferred over Langfuse if tracing is needed because data stays on our infra |
| Qdrant | Cloud free: 0.5 vCPU / 1 GB / 4 GB, no HA, no backups, no SLA | Vectors already live in Postgres; row counts not measured | **Reject for now**. Measure first; if vector search is slow, evaluate `pgvector` before a new service |
| CodeRabbit | Free for public repos; free CLI limited; private repos paid | Repo visibility not confirmed here; sending customs/licence code to a third party is a data decision | **Owner decision**; free only if repo is public |
| Better Stack | 10 monitors+heartbeats, 1 status page; logs 3 GB/3-day retention; 100k exceptions/mo | Uptime + heartbeat for Celery beat and the UDIN fetch worker are cheap wins; log shipping would leave the infra | **Recommend uptime/heartbeat only**; no business data in payloads |

## 3. Recommendation and cost-benefit
1. Do nothing new for AI tracing until there is an LLM call to trace (benefit 0 today, cost: new service + data egress).
2. Adopt **Better Stack heartbeats/uptime** behind an env flag: no new Python dependency (plain HTTPS ping from a Celery task), free tier covers it. Measurable benefit: detect a stalled sequential PDF-fetch worker.
3. Keep embeddings local and in Postgres; gather row counts and p95 match latency, then decide on `pgvector`.
4. Owner decides CodeRabbit by repo visibility and data policy.

## 4. Constraints honoured
No secrets in frontend/Git; feature flags + env vars only; no payment features in UDIN Registry/Document Library; sequential single-worker PDF fetching untouched; no migrations proposed.
