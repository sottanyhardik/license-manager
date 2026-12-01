# Rule-based bulk import mapping

`/mapping/bulk` searches all licence import items with case-insensitive description operators. Description conditions combine with AND or OR. HSN values match by OR and constrain the description result. Prefix exclusions reject a record if any entered prefix matches its HSN. Search preserves original descriptions and HSN strings.

PostgreSQL filters the source table. Redis retains matching IDs, exact identities, source revisions and licence IDs for 30 minutes. A user-scoped search token supports stable 50-row pages and select-all without sending the full selection to the browser. Paging hydrates only the displayed rows.

A selected record seeds the existing exact Description + HSN approval. The user sees that selecting one occurrence can update eligible exact siblings across licences. An explicit deselection vetoes that exact group. A changed source, new sibling or missing HSN excludes the group from the reviewed batch. The authoritative service still validates approvals, overrides, SION and HSN compatibility and writes mapping versions and audits.

Every confirmation queues a job on the default Celery worker and returns the receipt immediately after publication. The status endpoint shows progress and can recover an older receipt interrupted before publication. The existing product audit table stores the authenticated user's request ID, rule and result. PostgreSQL locks serialize duplicate requests and executions. A repeated request returns the original result, and a retry can redispatch an older queued receipt. Each exact identity uses a savepoint so an unexpected group failure rolls back that group. Each batch commits at most 10 exact identities and its progress checkpoint together. A retried worker resumes at the next checkpoint.

Bulk confirmation can carry multiple existing active Item Names. Every eligible exact group receives the full selection in one approval. The API still accepts the previous single-ID request format.
