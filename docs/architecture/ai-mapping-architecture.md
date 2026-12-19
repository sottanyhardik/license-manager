# AI-assisted mapping architecture

Status: describes what exists and gaps. No new code in this change.

## Existing (verified)
- `apps/license/models/product_matching.py`: `ProductMatchDecision` stores source description, `normalized_description`, `hsn_code`, `sion`, `suggested_item`, `chosen_item`, `confidence` (0-100), `explanation`, `checks`, `matcher` (version tag), `decision`, `previous_links`/`new_links`, `decided_by`, `decided_on`. `ProductTextEmbedding`, `ProductMatchingJob`, `ProductMatchSuggestion` support semantic jobs.
- Services: `product_embedding.py` (local ONNX MiniLM), `product_matching_semantic.py` (create/run/pause/resume job, merge_semantic).
- Owner rules: both mappings auto-replan, owner applies via UI, no agent DB writes; missing HSN/SION = map + "Not verified", only real conflicts block.

## Pipeline
raw description -> normalize -> alias/existing approved mapping -> HSN/SION checks -> semantic suggestion (local embeddings) -> confidence + explanation -> human approval -> approved decision becomes a reusable example.
Only approved decisions feed future matching; unapproved suggestions never do.

## Gaps (proposals, need owner approval)
1. Tiering: spec asks 98%+ auto-map. Conflicts with "no silent approval"; keep human approval until accuracy is measured on a labelled set.
2. Evaluation dataset: export approved `ProductMatchDecision` rows (description, HSN, SION, chosen item) into a versioned regression file; report top-1 accuracy and per-confidence-bucket precision. Source data is private, so the dataset stays in the repo only if anonymised/approved.
3. Hosted LLM: none today. If added, it only suggests and explains; deterministic checks run first; responses cached by description hash; traces via self-hosted Phoenix.

## Verification
Not run: this is documentation only.
