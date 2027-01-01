# Frontend security quick pass, diff 3fdc33a9..HEAD (66 frontend files)

- Secrets in diff: none added (regex scan of added lines for password/secret/token/api-key literals: no hits).
- dangerouslySetInnerHTML / innerHTML added: 0.
- Auth/token handling: no changes to AuthContext, axios/interceptors or token storage. Login.tsx changed only for inline field validation/a11y; it still calls `api.post("/auth/login/", form)`. PasswordReset.tsx diff contains no API/token changes.
- Tracked env files: `.env` (empty) and `frontend/.env` (VITE_API_URL only). No secrets.

## Findings
1. MEDIUM (pre-existing, not from this diff): default login credentials are hard-coded as fallbacks (`process.env.LM_PASSWORD || "<default>"`) in frontend/e2e/realApi.ts, data-bearing.real.spec.ts, package-download.spec.ts, financial-ledger-invoices.spec.ts, item-pivot.sticky.spec.ts, custom-ledger-download.spec.ts and frontend/route-authenticated-test.mjs; also quoted in ROUTE_BROWSER_TEST_FINAL_REPORT.md and QA_PHASE21_PERFORMANCE_AUDIT_FINAL.md. Commit 9232e93a says env vars are required, but these files still fall back. Recommend: remove fallbacks (throw if unset), rotate the account password if it was ever valid outside dev, scrub the two docs. Not changed here (out of scope; left for owner).
2. INFO: Saved Playwright session tokens are gitignored per 9232e93a; not re-verified beyond `git ls-files` showing none tracked.
