# Item Pivot summary identity

The Item Pivot Item Summary groups by canonical Item Name ID across the report's
licence population. It displays the active master name and lists associated SION
and HSN values separately. C969 entitlement categories remain a distinct report
section. The Excel summary uses the same name and grouping as the screen.

Current applicable Product Mapping approvals and deliberate row overrides govern
source identity. Active existing master links also support historical sources.
A persisted plan can identify its own share of a multi-name source when the
target is among the applicable names. Mixed, missing, or stale identities appear
in Unmapped Items. The summary never derives an Item Name from category text,
description similarity, or HSN.

The projection runs after the licence matrix and preserves its existing
allocation, apportionment and balance calculations. A confirmed BOE or Allotment
document name can label existing unallocated usage for display when the amounts
sum back to the original usage cell. Assigned transactions keep their existing
matrix allocation, and unallocated transactions still appear in the reconciliation
diagnostics. Item Report retains its Item Name and SION projection.

The summary uses a new response cache namespace. Import approvals, row override
changes and operational document confirmations invalidate Item Pivot responses
after their transaction commits.
