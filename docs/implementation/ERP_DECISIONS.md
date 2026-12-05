# ERP decisions

Canonical sources include [business rules](../../.claude/rules/business-rules.md), [owner decisions](../audit/SYSTEM_OWNER_DECISIONS.md) and [the finance decision log](../ERP_AUTONOMOUS_EXECUTION_STATUS.md).

- Preserve quantity and CIF independently, including original BOE precision and debit authority.
- Stable allocation replay preserves run, detail and plan IDs. Existing active plans block a conflicting commit against the same source.
- Configuration changes use a new draft. Publication snapshots selected group membership.
- A detail's BOE item pointer names its first active link. One-to-many utilisation rows preserve each BOE item and released history.
- Test deployment locally or in isolation. Remote operations follow repository approval rules.

## 2026-12-05 business requirements register v1.0

- Unit conversions use a global conversion master by default. Allocation does not add item-specific or SION-specific overrides unless explicitly configured later.
- Percentage allocations may total below 100%, leaving unallocated balance, and may exceed 100% only within available target capacity. No automatic redistribution is performed.
- Initial percentage quantity and CIF bases are fixed snapshots for the published/run configuration. BOE and allotment reduce remaining balances without rebasing historical entitlements.
- Unit-price maximum rates are ceilings. Eligible quantity may allocate fully within capacity, while CIF is capped and excess CIF remains unallocated.
- Published logical group membership is immutable. New membership changes require a new draft/version, and reports show original item rows with group details in drilldowns.
- BOE and allotment are independent utilisation streams unless explicitly linked by a user. Available entitlement subtracts allotment usage and BOE usage independently, with quantity and CIF validated separately.
- Historical BOE/allotment linking and multi-licence attribution are user-controlled. The system must not infer links or split attribution from descriptions, HSN, quantity, CIF or licence proximity.
- Licence-trade invoices use no GST for this workflow. TDS is automatic from configured effective-dated rules, with statutory sections/rates/thresholds to be configured before activation.
- ERP is the official accounting system of record for this workflow. Authorised accounting users may directly post payments, see full bank account numbers, and reopen resolved suspense entries only through audited correction history.
- Final integration, migration rehearsal and deployment readiness are local-only on the user's MacBook unless a future production/staging approval is explicitly granted.
