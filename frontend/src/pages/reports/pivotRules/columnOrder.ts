/** Moves one item by `delta` places; out-of-range moves leave the list unchanged. */
export function moveItem<T>(items: T[], index: number, delta: number): T[] {
    const target = index + delta;
    if (index < 0 || index >= items.length || target < 0 || target >= items.length) return items;
    const next = items.slice();
    [next[index], next[target]] = [next[target], next[index]];
    return next;
}

/** Block positions 10, 20, 30… in list order; the server sorts blocks by this number. */
export const blockPositions = (count: number) => Array.from({ length: count }, (_, i) => (i + 1) * 10);

const norm = (name: string) => name.split(/\s+/).filter(Boolean).join(" ").toUpperCase();

/** Adds a column unless blank or already listed (the server compares the same way). */
export function addColumn(columns: string[], name: string): string[] {
    const clean = norm(name);
    return !clean || columns.includes(clean) ? columns : [...columns, clean];
}

/** Moves the item at `from` so it sits at index `to` (drag-and-drop semantics); no-op when out of range. */
export function moveTo<T>(items: T[], from: number, to: number): T[] {
    if (from === to || from < 0 || to < 0 || from >= items.length || to >= items.length) return items;
    const next = items.slice();
    next.splice(to, 0, next.splice(from, 1)[0]);
    return next;
}
