# Frontend (frontend/src) business-rule audit

Scope: React/TS business logic only. Read-only audit; paths relative to `frontend/src`. Rule IDs are proposed (FE-*). Backend authority cites are verified file:line.

## 1) Rules table

| ID | Name | Domain | Description | Frontend location(s) | Backend authority | Flags |
|---|---|---|---|---|---|---|
| FE-01 | Allotment CIF FC = unit x qty | Allotment | cif_fc = unit_value x required_qty, toFixed(2) | pages/masters/hooks/useMasterFormCalculations.ts:115-121 | backend/apps/allotment/models/core.py:149 (Decimal, ROUND_HALF_UP) | float, toFixed (not half-up), no tests |
| FE-02 | Allotment unit price = cif/qty, ceil 3dp | Allotment | Math.ceil(x*1000)/1000 | useMasterFormCalculations.ts:125-131,142,160 | allotment/models/core.py:153 (ROUND_UP 0.001) | float ceil: 3.0/3 style binary noise can bump a .001 (e.g. 0.3*... x1000 = 300.00000000000006 -> ceil 301) |
| FE-03 | Allotment CIF INR <-> FC via exchange rate | Allotment/Currency | cif_fc = inr/rate; cif_inr = fc*rate, toFixed(2) | useMasterFormCalculations.ts:134-176 | allotment/models/core.py:158 (HALF_UP); views_actions.py:1265 | float; toFixed |
| FE-04 | Licence expiry default = +1 year (DFIA) | License | On licence_date change sets license_expiry_date = date+1y and registration_date = license_date | useMasterFormCalculations.ts:28-41 | No DFIA auto-expiry found (license/models/core.py:127 is a plain nullable field) | Frontend-only rule, UNCONFIRMED by backend; timezone: toISOString() converts local->UTC and can shift the day |
| FE-05 | Incentive licence expiry = +2 years | Incentive | date+2y | useMasterFormCalculations.ts:44-53 | license/models/core.py:2189-2192 (relativedelta years=2, only if expiry empty) | duplicate; FE overwrites user-entered expiry on every date edit, BE only fills empty |
| FE-06 | Registration no. = licence no. minus leading 0 | License | strips one leading "0" | useMasterFormCalculations.ts:22-25 | model field max_length=10 (core.py:141); no derivation found in BE | FE-only; no tests |
| FE-07 | Trade line amount (display) | Trade | QTY: qty x rate; CIF_INR: cif x pct/100; FOB_INR: fob x pct/100 | (a) pages/tradeFormHelpers.ts:94-99 (BigInt, half-up, qty 4dp/rate 3dp/pct 6dp); (b) pages/masters/NestedFieldArray.tsx:143-152 (float, toFixed(2)); (c) pages/TradeForm.tsx:519 | trade/models.py:558-566 (q2/q4, 0.001 rate) | DUPLICATE with CONFLICT (see 3.1). (a) tested (tradeFormAmount.test.ts); (b) untested |
| FE-08 | Trade reverse calc: rate/pct from amount | Trade | rate = amount/qty round 3dp; pct = amount/cif*100 round 3dp | pages/TradeForm.tsx:495-515 | none (BE derives amount only; models.py:570 ignores client amount) | float Math.round; pct stored 3dp here but computeLineAmount scales pct to 6dp (precision mismatch); FE-only rule |
| FE-09 | Incentive line amount | Trade | license_value x rate_pct/100 | tradeFormHelpers.ts:101-102; NestedFieldArray.tsx:158+ (float) | trade/models.py:632-634 | duplicate, same conflict as FE-07 |
| FE-10 | Trade total | Trade | sum of line amount_inr | TradeForm.tsx:528-533 (parseFloat sum); NestedFieldArray.tsx:809-831 | trade/models.py:372-374 (Sum, Decimal) | float sum on money; display can differ by paise from stored total |
| FE-11 | Trade HSN hard-coded 49070000 | Trade | forces hsn_code on every line | tradeFormHelpers.ts:25; TradeForm.tsx:141,382,1356; constants.js:37 | trade/models.py:532 (default), purchase_invoice_pdf.py:417-440, bill_of_supply_pdf.py:429 | 5 FE + 4 BE copies of same literal; hardcoded |
| FE-12 | Allotment-action qty/CIF pair clamp | Allotment | qty capped to server paired max; cif = round-half-up(qty x unit) unless qty == max then server cif | pages/AllotmentAction.tsx:569-597 | allotment/services/paired_allocation_max.py:42,69 (ROUND_UP cents) | CONFLICT (3.2): FE half-up vs BE round-up |
| FE-13 | Max allocation (server-owned) | Allotment | reads paired_max_qty/cif only; no re-derivation | AllotmentAction.tsx:533-548 | paired_allocation_max.py | COMPLIANT model (consumes backend) |
| FE-14 | Min-value filter / ready gate | Allotment | hides inputs if max.value < min filter; ready if qty>0 and cif>0 | allotmentAction/AvailableLicenseCard.tsx:70-95; AllotmentAction.tsx:622-634 | backend validates on POST | UI gating; acceptable |
| FE-15 | Avg unit price = actualCif/actualQty | Allotment display | toFixed(2) | AvailableLicenseCard.tsx:86 | none | 2dp for a 3dp price; display only |
| FE-16 | Planning row CIF = q x p; price = c/q | Planning | planned_cif_fc = fmt2(q*p); unit_price = fmt2(c/q), half-up 2dp | components/planning/PlanningEditor.tsx:62-65,774-777 | docs/MASTER_CALCULATION_REGISTER.md PLAN-002/003/012 (_r2); unit price elsewhere 3dp | precision mismatch 2dp vs 3dp; float |
| FE-17 | Plan group status derivation | Planning | maps presentation_status; else derives completed/partial/over from balances with 1e-6 epsilon | PlanningEditor.tsx:213-285, 336, 435-450, 700-701 | backend presentation_status/operational_status (consumed first) | fallback local rule duplicates BE; hardcoded 1e-6 epsilon; UI sum of splits (260,433,684-699,1041-1049,1241-1245) re-aggregates qty/CIF |
| FE-18 | Percent-strategy must total 100 | Planning | sum(percentage) vs 100, tolerance 0.001 | pages/planning/AllocationStrategyEditor.tsx:295,384-388 | owner decision: %-pool enforced at allocation (memory) | float sum, hardcoded 100/0.001; BE authority not verified here |
| FE-19 | Distribute allocation across BOEs | License balance | sequential fill, two independent budgets, eps 0.005, round2 | pages/license-balance/allocationMath.ts:18-70 | no single BE twin found | float; own round2 (Math.round(n*100), no EPSILON) differs from PlanningEditor round2 (+EPSILON); has unit tests (licenseBalanceHelpers.test) |
| FE-20 | Common-balance / all-zero-CIF licence | Ledger | if items share balance or all item cif_fc=0, use licence-level get_balance_cif else sum item balances | pages/masters/tables/LedgerTab.tsx:494-520 (isCommonCifBalance) | docs/decisions/LEDGER_BALANCE_CONVENTION_DECISION.md | FE re-implements BE convention; no tests found |
| FE-21 | Ledger/BOE/allotment totals | Ledger | sum Number(cif_fc), qty | LedgerTab.tsx:237-238,364-365,508-523; license-overview/BoesTab.tsx:97; AllotmentsTab.tsx:85-86 | backend summaries | float sums; FOB/CIF fallback `e.cif_fc ?? e.fob_fc` (523) mixes export FOB with CIF |
| FE-22 | Licence ledger display totals | Ledger | purchase/sale/profit with `|| fallback` sums | pages/licenseLedgerData.ts:105,185 | ledger API total_* | `||` treats legitimate 0 as missing -> falls back to client sum (profit_loss, bill totals) |
| FE-23 | Item report totals | Reports | sum available_quantity; dedupe per license then sum running balance / balance_cif | pages/reports/itemReport/ItemReportTotalsBar.tsx:18-52; ItemReportTable.tsx:383-404 | backend item_report | TWO copies (bar + table) of same dedupe logic; `||` fallback to deprecated available_balance |
| FE-24 | Item-pivot summary unit price | Reports | planned_cif / balance_qty (blank if qty<=0) | pages/reports/itemPivotReportUtils.ts:63-64,96-110 | none (BE pivot = canonical engine per owner decision) | FE-derived money ratio; division of floats |
| FE-25 | Pivot item summary rollup | Reports | total_cif summed from licence totals; RUTILE adds UNIT PRICE column; hide zero columns | itemPivotReportUtils.ts:26-49,83,146; ItemPivotReport.tsx:246 | BE pivot totals (D1-D4 decisions) | hardcoded category 'RUTILE' and 'UNCLASSIFIED' (25-30, 61-62); `hasPivotValue` treats 0 as hidden |
| FE-26 | Dashboard expiry badge | Dashboard | <=0 or <=7d destructive; <=15d warning; else neutral | pages/Dashboard.tsx:86-90,165-175 | dashboard.py:120-150 (30-day window, live balance >= $100) | CONFLICT (3.3); hardcoded 7/15/30; getExpiryDays uses Date.now() and Math.ceil (timezone) |
| FE-27 | Dead shared constants | Config | MIN_CIF_THRESHOLD=500, MIN_BALANCE_THRESHOLD=100, EXPIRY_WARNING_DAYS=30, ALLOTMENT_VALUE_BUFFER=20, DEFAULT_HSN_CODE | constants.js:13-37 | BE dashboard.py:142 ($100); filtersets.py:170 (30d) | grep shows no importer; contradict Dashboard.tsx (15d) and BE; risk of false authority |
| FE-28 | Role -> write permission map | Authorization | licenses->LICENSE_MANAGER etc.; masters -> superuser or USER_MANAGER; ACCOUNT_ACCESS edits invoice_no | pages/masters/MasterList.tsx:148-166; utils/roleConstants.js; routes/AppRoutes.tsx | backend permission classes (enforcement) | 96 call sites of hasRole/hasAnyRole; UI gating only, must mirror BE; partial tests (masterRoles.test.ts) |
| FE-29 | Generic field validators | Validation | required/number/min/max/decimal/email/etc. | utils/formValidation.js:1-150+ ; used by TradeForm.tsx:536-600, masters/hooks/useMasterFormSubmit.ts | DRF serializers | DUPLICATE of BE validation; loose (Number("") etc.); no test file found |
| FE-30 | Frozen (ledger-imported) BOE rows kept | BOE | preserve is_frozen rows when allotment re-fetched; dedupe by sr_number; exchange_rate only if current is 0 | useMasterFormCalculations.ts:60-110 | BOE serializer/frozen rule (not verified) | FE merge semantic; exchange_rate falsy-0 test |
| FE-31 | Transfer letter CIF edit | TL | first selected item of a licence gets edited total, rest "0" | components/TransferLetterForm.tsx:140-150 | TL generator | FE allocates a money total by array order; weird business rule, no test |
| FE-32 | Download-window defaults | Reports | MAX_DAYS=365, DEFAULT_DAYS=365 | components/reports/licenseExportHelpers.ts:2; pages/reports/DownloadLicense.tsx:19; pages/reports/downloadLicenseHelpers.ts:1 | ? | same literal 3x |
| FE-33 | Session timers | Auth | idle 30 min, refresh 5 min early | context/AuthContext.tsx:24-26 | JWT lifetime settings | hardcoded; must match token TTL |
| FE-34 | Number formatting (Indian grouping, Cr/L) | Display | formatIndianNumber(2dp), compact Cr>=1e7, L>=1e5 | utils/numberFormatter.js:1-130 (tested) | n/a | toFixed-based rounding of floats |

## 2) Duplicates

| Rule | Copies | Identical? |
|---|---|---|
| Trade line amount | tradeFormHelpers.ts:94 ; NestedFieldArray.tsx:143 ; backend trade/models.py:558 | No (BigInt half-up vs float toFixed vs Decimal) |
| Incentive amount | tradeFormHelpers.ts:101 ; NestedFieldArray.tsx:158 ; models.py:632 | No |
| Allotment CIF/unit price | useMasterFormCalculations.ts:115-176 ; AllotmentAction.tsx:589 ; PlanningEditor.tsx:774 ; allotment/models/core.py:149-158 | No (3 rounding modes) |
| round2 | PlanningEditor.tsx:63 (+EPSILON) ; allocationMath.ts:18 (none) ; AllotmentAction.tsx:589 (inline) | No |
| Number formatters | numberFormatter.js ; PlanningEditor.tsx:66-67 (en-US) ; LedgerTab.tsx:154,168 ; itemReport/ItemReportTable.tsx:42-46 ; reconciliationHelpers.ts:47 ; license-balance/licenseBalanceHelpers.ts:6 ; LicensesTable.tsx:576 ; MasterList.tsx:1111 ; AllotmentsTable.tsx:53 ; ItemPivotReport.tsx:195 ; SionNormReport.tsx:76 ; LicenseLedger.tsx:140 ; ItemReportTotalsBar.tsx:18-52 (en-IN inline) | No: en-US vs en-IN grouping, 2 vs 3dp for qty (PlanningEditor 3dp, numberFormatter 2dp) |
| toFiniteNumber | licenseLedgerData.ts:105 ; LicenseLedgerDetail.tsx:36 ; itemPivotReportUtils.ts:5 | Not verified identical |
| Licence expiry (+2y) | useMasterFormCalculations.ts:44 ; license/models/core.py:2192 | Similar; overwrite-vs-fill-empty differs |
| Item-report dedupe totals | ItemReportTotalsBar.tsx:25-52 ; ItemReportTable.tsx:390-404 | Same intent; separate code |
| HSN literal | see FE-11 | Identical literal |
| Expiry thresholds | Dashboard.tsx:86-88 ; constants.js:16 ; dashboard.py:131 ; filtersets.py:170,416 ; item_report.py:28 (15d grace) | No |

## 3) Conflicts

3.1 Trade amount rounding. Example: cif_inr 10.05, pct 10. Backend Decimal 1.005 -> q2 ROUND_HALF_UP = 1.01 (models.py:562); NestedFieldArray float 10.05*10/100 = 1.005 -> toFixed(2) = "1.00"; tradeFormHelpers BigInt gives "1.01". Form row shows 1.00 while saved/BE = 1.01. TradeForm.tsx:519 then runs Number(computeLineAmount) (correct) but NestedFieldArray recomputes on each edit with the float path, so the visible amount depends on which editor touched it. Impact: invoice paise mismatch, totals on screen differ from stored totals.

3.2 Allotment action CIF rounding. Unit 0.335, qty 3 -> true 1.005. FE AllotmentAction.tsx:589 half-up float -> 1.00 (1.005 binary noise); BE paired_allocation_max.py:42/69 ROUND_UP -> 1.01. Only saved from the typed value at max qty (FE uses server pair there), so sub-max entries may be 1 cent lower than BE expectation and be rejected or under-debited. Also allotment/models/core.py:149 uses HALF_UP for cif_fc while the allocation module uses UP: two backend modes too (backend conflict, noted for the backend audit).

3.3 Expiry thresholds. FE Dashboard badge: red <=7d, amber <=15d; BE "expiring soon" = 30 days and only when live balance >= $100 (dashboard.py:120-150); constants.js says 30 and $100/$500 but is unused. A licence 20 days out is counted "expiring" by BE but shows a neutral badge on FE; a 10-day licence with $0 balance is excluded from BE count but shows amber on the list.

3.4 Licence expiry. DFIA form auto-sets +1 year (FE-04) with no backend equivalent; incentive +2y (BE-confirmed). Example: licence_date 2026-03-15 -> FE DFIA expiry 2027-03-15 (and toISOString in local TZ e.g. IST can yield 2027-03-14). Business impact: wrong default expiry if DFIA validity differs (DGFT DFIA is normally 18 months/issuer-specific); needs owner confirmation.

3.5 Quantity precision. PlanningEditor shows qty 3dp and rounds CIF/price to 2dp; numberFormatter.formatQuantity shows 2dp; owner decision D-F says qty 3dp. Display of 1234.5678 kg: 1,234.568 vs 1,234.57.

3.6 Pct precision. TradeForm.tsx:510 rounds pct to 3dp, computeLineAmount uses 6dp; a back-solved pct 12.3457 (stored 12.346) re-multiplied gives a different amount than the typed amount (paise drift).

3.7 `||` fallbacks treating 0 as missing (licenseLedgerData.ts:185; ItemReportTotalsBar.tsx:31): a real zero balance falls back to deprecated `available_balance` or client-computed sum.

## 4) Gaps

- Float arithmetic on money/qty (no Decimal lib): FE-01,02,03,07(b),08,09(b),10,12,16,19,21,24, PlanningEditor sums.
- No central rounding policy in frontend: at least 4 different round helpers (toFixed, Math.round+EPSILON, Math.round, Math.ceil, BigInt half-up).
- Currency mixing: CIF FC (USD) and INR share component state in allotment form (useMasterFormCalculations.ts:134-176) and trade (cif_inr/fob_inr); LedgerTab.tsx:523 `cif_fc ?? fob_fc` mixes FOB and CIF in one sum; PlanningEditor fmtUsd hardcodes "$" (67) while ledger uses "₹" (LicenseLedger.tsx:140); currency symbol is decided by component, not data.
- Rules with no tests found: FE-01..06, FE-08, FE-10, FE-12 (AllotmentAction.test.tsx not verified for rounding), FE-16, FE-18, FE-20, FE-21, FE-29, FE-31, role map beyond masterRoles.test.ts. Tested: tradeFormHelpers amount, numberFormatter, license-balance helpers, Dashboard/contract, ledgerDisplayRows.
- Dead code: constants.js values (FE-27).
- Timezone risk: toISOString().split('T')[0] and Math.ceil((date - Date.now())/86400000).

## 5) Frontend-embedded rules (should consume backend authority)

| Rule | FE location | Backend authority to consume |
|---|---|---|
| Allotment cif/unit/INR derivation | useMasterFormCalculations.ts:115-176 | allotment/models/core.py:149-158 (expose a preview endpoint or return derived fields) |
| Trade amount (two float copies) | NestedFieldArray.tsx:143-158; TradeForm.tsx:495-515 | trade/models.py:558,632 (keep only tradeFormHelpers BigInt, or call a calc endpoint) |
| Trade total | TradeForm.tsx:528-533 | trade/models.py:372-374 (recompute_totals) |
| DFIA +1y expiry, registration number | useMasterFormCalculations.ts:22-41 | license model/serializer (needs owner-confirmed rule) |
| Incentive +2y | useMasterFormCalculations.ts:44-53 | license/models/core.py:2192 |
| Expiry severity 7/15/30 | Dashboard.tsx:86-90 | dashboard.py:131-150 (return severity/days_to_expiry already partly returned) |
| Plan status fallback + epsilons | PlanningEditor.tsx:213-285 | backend presentation_status/operational_status |
| %-pool sum to 100 | AllocationStrategyEditor.tsx:295,384 | BE enforcement (owner decision: at allocation) |
| Allocation distribution across BOEs | license-balance/allocationMath.ts | BE allocation service (single authority) |
| Common-balance licence detection | LedgerTab.tsx:494-520 | ledger balance convention (docs/decisions/LEDGER_BALANCE_CONVENTION_DECISION.md) |
| Ledger/item-report totals | LedgerTab.tsx; ItemReportTotalsBar.tsx; ItemReportTable.tsx; licenseLedgerData.ts:185 | API summary fields (total_*), no client re-sum |
| Item-pivot summary unit price, RUTILE column | itemPivotReportUtils.ts:26-64 | pivot engine (planned_cif / balance_qty computed server-side) |
| HSN 49070000 | tradeFormHelpers.ts:25, TradeForm.tsx:141,382,1356, constants.js:37 | trade/models.py:532 |
| Role->entity write map | MasterList.tsx:151-166; roleConstants.js | backend permission classes / roles endpoint |
| Field validators | utils/formValidation.js | DRF serializer errors |
| Session timers | AuthContext.tsx:24-26 | JWT settings |

## Summary
1. 34 FE rules catalogued; the compliant pattern is AllotmentAction (consumes server paired max), the rest re-derive backend math.
2. Worst conflicts: trade amount float-vs-Decimal (1.00 vs 1.01), allotment cent rounding (half-up vs round-up), expiry thresholds 7/15 (FE) vs 30 + $100 (BE).
3. DFIA +1y expiry and registration-number derivation exist only in the frontend and are unconfirmed by backend.
4. No frontend rounding policy: 5 different rounding methods; float on money throughout; CIF FC (USD) and INR/FOB mixed in shared sums and symbols.
5. Many rules untested; constants.js holds dead contradictory thresholds and should be deleted or wired up.
