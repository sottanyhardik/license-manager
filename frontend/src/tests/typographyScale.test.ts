import { describe, expect, it } from "vitest";

// Guard: the UI uses exactly four font sizes (12/14/16/20px). See docs/ui-ux/DESIGN-DECISIONS.md.
const APPROVED = new Set([12, 14, 16, 20]);
// print/PDF templates and the a11y contrast helper are not UI typography
const SKIP = [/\.test\./, /lib\/accessibility\.ts$/, /utils\/pdfPreview\.js$/, /exporters?\//i];
const files = import.meta.glob("/src/**/*.{ts,tsx,js,jsx,css}", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

const px = (n: string, unit?: string) => (unit === "rem" || unit === "em" ? parseFloat(n) * 16 : parseFloat(n));

describe("typography scale", () => {
  it("uses only the four approved font sizes", () => {
    expect(Object.keys(files).length).toBeGreaterThan(100); // glob actually found the sources
    const bad: string[] = [];
    for (const [rel, text] of Object.entries(files).filter(([f]) => !SKIP.some((r) => r.test(f)))) {
      const checks: [RegExp, number, number?][] = [
        [/font-size:\s*([0-9.]+)(px|rem|em)\b/g, 1, 2],
        [/fontSize:\s*['"]?([0-9.]+)(px|rem)?['"]?/g, 1, 2],
        [/\btext-\[([0-9.]+)(px|rem|em)\]/g, 1, 2],
      ];
      for (const [re, g, u] of checks)
        for (const m of text.matchAll(re)) if (!APPROVED.has(px(m[g], u ? m[u] : undefined))) bad.push(`${rel}: ${m[0]}`);
      for (const m of text.matchAll(/\btext-(2xl|3xl|4xl|5xl|6xl|7xl|8xl|9xl|xl)\b/g)) bad.push(`${rel}: ${m[0]}`);
    }
    expect(bad).toEqual([]);
  });
});
