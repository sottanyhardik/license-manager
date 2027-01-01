# Implementation roadmap (2027-01-01)

Source: audits 00-09 here + `docs/master-transformation/*`. Branch `feature/fix-to-production` @ 9639941e. No commits/pushes without owner; no worktrees; no DB writes on the shared local DB.

Order: Inc 3 Allotment+BOE -> 4 Planning+Mapping -> 5 Item Pivot+Reports -> 6 Financial integrity -> 7 Security -> 8 UI/UX+Browser QA -> 9 Certification.

Gates per point: understand -> failing test first -> implement -> focused tests -> module suite (unique `TEST_DB_NAME`) -> Playwright (real spec, `LM_REAL_E2E=1`) -> independent review -> tracker update.

Owner-decision blockers (do not implement): DEF-013, DEF-016 (stored qty floor/ARO), DEF-018 option C, DEF-019, E132 CHEESE price 5.50 vs 7.00, split-vs-standalone rule priority, E126 REBALANCE, item-name auto-link switch, password-reset policy, OBS-002.
