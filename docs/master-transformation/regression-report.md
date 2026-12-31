# Baseline regression report (2026-12-31, HEAD 7850f488, dirty tree)

| Check | Command | Result |
|---|---|---|
| Backend | `cd backend && TEST_DB_NAME=test_lm_baseline_1 .venv/bin/python -m pytest --no-cov -o addopts=""` | 3283 passed, 0 failed (531 s) |
| Typecheck | `npm run typecheck` | exit 0 |
| Lint | `npm run lint` | 0 errors, 10 warnings (unused vars in e2e files) |
| Unit | `npm test` (vitest) | 91 files / 630 tests passed |
| Build | `npm run build` | OK; largest chunk 818 kB (222 kB gzip) |
| Not run | Playwright e2e, accessibility, perf benchmarks | need a seeded browser env |

Note: the root `.venv` lacks Django/pytest; `backend/.venv` is the working interpreter.
