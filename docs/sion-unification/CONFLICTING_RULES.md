# Conflicting / missing rules: import item mapping (Audit B)

Compared with the brief's priority order: (1) exact HSN, (2) HSN hierarchy, (3) exact normalised description, (4) approved synonym, (5) configured description rule, (6) manual.

## Priority order: what the code actually does
| Brief step | Current behaviour | Evidence | Verdict |
|---|---|---|---|
| 1 exact HSN | Only inside norm-specific `Q` filters (`hs_code__hs_code__startswith=...`, note: `startswith` on the full 8-digit string, so a 4/6-digit code in the filter is a prefix match) | `item_matcher.get_item_filters` | Not a standalone stage; mixed with description in each filter |
| 2 HSN hierarchy | Implicit via `startswith` / `_description_hsn_prefix_q` regex; no parent/child table | item_matcher L15 | No hierarchy model |
| 3 exact normalised description | Not done. Matching is `icontains`/iregex on raw description; `ItemNameModel.normalized_name` is the identity key of the OUTPUT item only | item_matcher, core/models L392 | Gap |
| 4 approved synonym | `SionInputAliasConfig` (exact normalised alias, scoped output_item > sion > global) exists but has no approval field and is not consulted by `item_matcher`; only `SionProductClassifier` (percentage capacity) reads it | sion_rule_resolver L56-110 | Gap: synonyms do not drive mapping |
| 5 configured description rule | `SionPlanningRule.expression` (planning target), pivot rules (report), `item_matcher` Q list (code constants). Three stores | see DUPLICATE_LOGIC | Fragmented |
| 6 manual | M2M `items` editable via licence serializer/UI; no flag that a link is manual vs auto | `LicenseImportItemsModel.items` | Works, not distinguishable |

The matcher does NOT rank. Every filter config that matches adds a link; there is no precedence between HSN and description matches.

## Per-mapping fields the brief asks for vs. reality
Import item -> ItemName M2M is a bare Django through table: no `method`, `confidence`, `status`, `approved_by`, `approved_at`, `source_rule`, `created_at`, history. Grep for "Not verified" / `NOT_VERIFIED` in `backend/apps` (non-test) returns only PDF-signature text in `dfia_pdf.py`; the owner policy "missing HSN/SION -> map + 'Not verified'" has NO implementation. A `status` exists only for the other mapping (actual usage -> planning target): `MAPPED_EXPLICIT`, `MAPPED_DETERMINISTIC`, `UNMAPPED_AMBIGUOUS`, `UNMAPPED_NO_TARGET`, `INVALID_PERSISTED_TARGET` with `planning_mapping_source` (`USER_SELECTED`, `UNIQUE_TARGET`) on Allotment/BOE rows.

## Conflicts between rules
1. Multiple matches linked together. A line matching two base names gets both ItemNames (M2M add for every match). No ambiguity flag; downstream `item_key` joins all names. Brief: ambiguous must not be auto-confirmed.
2. Auto-link only when unlinked (`items.exists()` / `_link_count=0`). A changed description or HSN never re-maps; stale links persist until manual edit. Item-name link changes trigger replan, but HSN/description edits do not re-evaluate the link.
3. Norm scoping: name is `"<base> - <applicable_norms[0]>"`; for a multi-norm licence the first norm wins in list order (from `values_list(...).distinct()`, order unspecified). Packaging uses `_resolve_packaging_norm` instead. Two different rules for norm choice.
4. `match_import_item_to_items` requires the ItemNameModel to pre-exist (except packaging, which get_or_creates); a missing master silently yields no mapping and no "unmapped" record.
5. `is_olive_oil_allowed` guard applied in matcher but pivot/planning classifiers do not share it.
6. Text normalisation differs: matcher `icontains` (case-insensitive, whitespace exact) vs pivot `fold` (keeps `%`) vs resolver (upper, collapse). Same line can be A in one and B in another (02 audit risk list).
7. Planning-target mapping refuses to guess (ambiguous/none -> UNMAPPED) while the item-name mapping happily links all matches: opposite policies in two adjacent mappings.
8. Duplicate alias handling: `alias_normalized` is globally UNIQUE, so the same alias cannot be scoped differently per SION/output item, contradicting the model's own scope hierarchy (sion/output_item fields are effectively single-use).
9. Unmapped detection: no query/endpoint lists import items with zero ItemName links; only the planner skip and `UNMAPPED_*` statuses on the target side. `ImportItemSuggestionView` returns at most one item for C969 only and never persists.
10. Approval/history: none for the M2M link (no audit row per link; `AuditModel` on ItemNameModel only). Alias table has `AuditModel` timestamps but no approval workflow.

## Owner-decision items (do not invent; need a decision)
- Exact schema/status vocabulary for import-item mapping (method, confidence scale, 'Not verified' state) and where it is stored (new through model vs side table). Alternatives: (a) explicit through model on `items` (invasive migration), (b) additive side table `ImportItemMapping(import_item, item_name, method, confidence, status)` with M2M kept as the projection. Not decided here; add to OWNER_DECISIONS.md.
- Whether multi-match becomes "candidate, needs review" instead of auto-link (contradicts current silent behaviour relied on by existing licences).
- Whether `SionInputAliasConfig` gains an approval flag and becomes step 4.
