# DFIA manual effective price

The manual Plan Utilization editor submits a requested unit price per line. The same locked Decimal allocation waterfall serves the preview and the save. It reserves the other active lines first, applies the existing quantity caps, then rounds a constrained unit price down to the stored cent precision. The remaining CIF can therefore contain a small amount that would require a fraction of a cent per unit to spend.

The opening pool is the lower of the canonical live financial balance and the gross licence entitlement after eligible BOE debits and unlinked allotments. A zero or negative opening blocks positive planning. An edited line is priced as a new requested quantity against the pool. Its allocation provenance stores the requested price and the attributed usage quantity at save time.

Plan Utilization reads reprice outstanding managed quantities from current data. Existing reservations are protected in planning priority and FIFO order. Available CIF can restore a previously reduced price up to the saved requested value. Attributed BOE or allotment quantities already present at save do not release the new line's reservation, and linked allotments do not count again when the BOE takes over. A transaction with ambiguous attribution remains a licence-level debit and receives no line-level reservation credit. Legacy plans without a per-target baseline retain their saved CIF reservation.

The saved planning target and actual transaction values are separate records. Post-transaction live repricing affects Plan Utilization and subsequent manual pricing. Existing allotment enforcement continues to use its saved-plan and live licence caps. The feature uses existing JSON provenance, so it requires no schema migration.
