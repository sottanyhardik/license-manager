export type ItemName = { id: number; name: string };

// A save applies to every similar line (same description + HSN), so every other line in the list must show — and later send as
// its "expected" links — the saved result, or its own next save would be refused as "changed since you loaded them".
export const savedLineItems = new Map<number, ItemName[]>();
const listeners = new Set<() => void>();
export const applySaved = (ids: number[], names: ItemName[]) => { ids.forEach((id) => savedLineItems.set(id, names)); listeners.forEach((l) => l()); };
export const clearSavedLineItems = () => { savedLineItems.clear(); listeners.forEach((l) => l()); };
export const subscribeSavedLineItems = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };

/** The Item Names linked on one licence import line. A change saves at once for every record with the same description + HSN
 * (the same global save as Licence detail → Import Items), so all similar lines follow. */
