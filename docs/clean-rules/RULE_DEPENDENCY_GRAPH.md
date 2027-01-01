# Rule Dependency Graph (target design)

Derived from the audit: rules depend downward only; no cycles. Domains never import `pivot`/`reporting`; reporting consumes everyone.

```mermaid
graph TD
  FX[fx/exchange-rate + rounding policy] --> CIF[cif_rules: CIF FC USD, CIF INR]
  FX --> FOB[fob_rules: FOB INR]
  CIF --> LIC[license_rules: balance, status, expiry, null-DFIA threshold]
  FOB --> LIC
  LIC --> BOE[boe_rules: BOE debit, hidden BOE, duty]
  LIC --> DFIA[dfia_rules: entitlement, item qty]
  BOE --> ALLOT[allotment_rules: paired max, $20 buffer, final settlement]
  DFIA --> ALLOT
  ALLOT --> RECON[reconciliation_rules: tolerances]
  SION[sion_rules: norms, rule identity/version] --> PLAN[planning_rules: split %, priority, override, CIF-short]
  DFIA --> PLAN
  PLAN --> PIVOT[pivot_rules: D1-D4, D-A..D-F attribution]
  ALLOT --> PIVOT
  PIVOT --> REPORT[reporting_rules: item report, dashboard, exports]
  LIC --> REPORT
  RECON --> REPORT
  REPORT --> FE[React: display only]
```

Known current violations (from audit): MV SQL mixes INR into USD balance; Item Report does not follow Item Pivot D1-D3; three engines disagree on CIF-short; FE re-derives allotment/trade/expiry math. See CONFLICTING_RULES.md.
