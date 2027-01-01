# Owner review lists (Increment 12)

Date 2027-01-01. READ-ONLY on the local `lmanagement` DB (snapshot; re-sync happens). Nothing below has been applied.
Decisions: BOE link is the authority for `is_boe`; stored item quantity should match the Decimal service (owner, 2027-01-01).
Both data corrections are to be applied only after you review these lists.
The CSV lists are local only (`*.csv` is git-ignored; they contain company names). Regenerate with the scripts in `evidence/` via `manage.py shell < script`.

## 1. `is_boe` drift: 4,821 allotments (`evidence/is_boe_mismatches.csv`)
| Mismatch | Rows | Proposed fix |
|---|---|---|
| linked to a BOE but `is_boe=False` | 4,809 (2021: 64, 2022: 152, 2023: 207, 2024: 530, 2025: 813, no arrival date: 3,042) | set `is_boe=True` |
| `is_boe=True` but no BOE link | 12 | set `is_boe=False` |

The balance engine, licence overview and ledger already use the M2M link and document `is_boe` as a stale hand-maintained cache, so money
figures do not change. Two readers of the **flag** would change behaviour once it is corrected:
- `license/views/dashboard.py:176`, the recent "pending allotments" list (`is_boe=False OR no link`): the 4,809 currently appear as pending; they would drop out. The dashboard *count* already uses the link only, so list and count would finally agree.
- `license/services/planning_usage_reconciliation.py:123-124` (`allotment__is_boe=False`): the 4,809 currently pass this filter and would be excluded. This is the one to review: it feeds planned-usage reconciliation.
Proposed apply plan: (1) reversible data migration that sets the flag from the link (stores the prior value for rollback); (2) an `m2m_changed` signal keeps the flag in sync, replacing the hand-maintained writes in `bill_of_entry/serializers.py`; (3) later, switch the two flag readers to the link.

## 2. Stored item quantity vs Decimal service (`evidence/item_qty_review_list.csv`, 185 rows; script `evidence/item_qty_diff.py`)
27,618 import items compared (`stored available_quantity` vs `ItemBalanceCalculator.calculate_available_quantity_for_items`):
| Kind | Items | Meaning |
|---|---|---|
| match | 3,063 | already equal |
| integer floor only | 24,370 | stored value is the service value rounded down to a whole unit (difference < 1); fixed by writing 3dp Decimal |
| hidden-BOE | 30 | stored value also subtracts hidden previous-owner debits; the service excludes them, so availability **rises** (e.g. item 40551: stored 207,575 -> service 881,840) |
| stale | 155 | stored value was never refreshed and **overstates** availability (e.g. item 2393: stored 3,838,607 vs actual 10.000; the writer itself would store 10.00 today) |

Findings: the 155 stale rows are a refresh problem, not a formula problem; running the writer (or the service) corrects them regardless of the decision. Allocation paths
already use the service, so allocations are protected; listings/pivot fed by the stored field are not. The 30 hidden-BOE rows are the only ones where the decision changes
real availability; the 24,370 floor rows change by fractions only.
Proposed apply plan: (1) change `core/scripts/calculate_balance.py` to Decimal/3dp and exclude hidden BOEs (shared with the service, not a second formula); (2) run a one-off refresh of all items in a
separate, reviewed step (writes to stored fields and triggers replans), never automatically.
