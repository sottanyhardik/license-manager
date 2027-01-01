import { expect, test, type Page } from "@playwright/test";
import { api, cents, num, signIn } from "./realApi";

/** Trade create/edit/delete money checks through a real browser session. Opt-in; isolated seeded test DB only. One spec file per harness run. */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "default" }); // report every result; order is file order with --workers=1

const LICENCE = 2509;
const OWNER = 1; // E2E Browser Exporter
const OTHER = 2; // E2E Browser Counterparty
const today = new Date().toISOString().slice(0, 10);
let itemId = 0;
let seq = 0;
const P = "E2E-T-";

type Line = Record<string, unknown>;
const qtyLine = (qty: number, rate: number, extra: Line = {}): Line => ({ sr_number: itemId, mode: "QTY", qty_kg: qty, rate_inr_per_kg: rate, cif_fc: 0, description: "E2E", hsn_code: "49070000", ...extra });
const cifLine = (cif: number, pct: number, extra: Line = {}): Line => ({ sr_number: itemId, mode: "CIF_INR", cif_inr: cif, pct, cif_fc: 0, description: "E2E", hsn_code: "49070000", ...extra });
const trade = (direction: "PURCHASE" | "SALE", lines: Line[], extra: Line = {}) => ({
  direction, license_type: "DFIA", invoice_number: `${P}${Date.now()}-${++seq}`, invoice_date: today,
  from_company: direction === "PURCHASE" ? OTHER : OWNER, to_company: direction === "PURCHASE" ? OWNER : OTHER, lines, ...extra,
});
const balance = async (page: Page) => num(((await api(page, "GET", `licenses/${LICENCE}/`)).json as any).get_balance_cif);
const ctx = async (page: Page) => {
  await signIn(page);
  itemId = ((await api(page, "GET", `licenses/${LICENCE}/`)).json as any).import_license[0].id;
  expect(itemId, "context discovery failed").toBeGreaterThan(0);
};
const create = (page: Page, body: object) => api(page, "POST", "trades/", body);
const totals = (t: any) => ({ sub: cents(num(t.subtotal_amount)), round: cents(num(t.roundoff)), total: cents(num(t.total_amount)) });

test.afterEach(async ({ page }) => {
  // Remove anything a test created (including auto-created counterparts) so tests stay independent.
  const list: any = (await api(page, "GET", `trades/?search=${P}&page_size=100`)).json;
  for (const t of list?.results ?? []) await api(page, "DELETE", `trades/${t.id}/`);
});

test("QTY mode: 250.5 kg x 33.33 = 8349.165 -> 8349.17 half-up; rounded to rupee 8349.00, roundoff -0.17", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", [qtyLine(250.5, 33.33)]));
  expect(r.status, r.text).toBe(201);
  expect(totals(r.json)).toEqual({ sub: 834917, round: -17, total: 834900 });
});

test("CIF_INR mode: 100000.55 x 7.5% = 7500.04125 -> 7500.04; total 7500.00, roundoff -0.04", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", [cifLine(100000.55, 7.5)]));
  expect(r.status, r.text).toBe(201);
  expect(totals(r.json)).toEqual({ sub: 750004, round: -4, total: 750000 });
});

test("multi-line: subtotal is the sum of line amounts, rounded once at the end", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", [qtyLine(250.5, 33.33), cifLine(100000.55, 7.5)]));
  expect(r.status, r.text).toBe(201);
  expect(totals(r.json)).toEqual({ sub: 1584921, round: -21, total: 1584900 }); // 8349.17 + 7500.04 = 15849.21
});

test("rupee rounding is half-up: 100.50 -> 101.00 (roundoff +0.50)", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", [qtyLine(1, 100.5)]));
  expect(r.status, r.text).toBe(201);
  expect(totals(r.json)).toEqual({ sub: 10050, round: 50, total: 10100 });
});

test("a client-supplied amount_inr is ignored; the server recomputes from the mode formula (DEF-009)", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", [qtyLine(10, 10, { amount_inr: 5 })])); // formula would give 100.00
  expect(r.status, r.text).toBe(201);
  expect(totals(r.json).sub).toBe(10000); // DEF-009: 10 x 10 = 100.00, the stray 5 is dropped
});

test("SALE line debits the licence by exactly its cif_fc; deleting the trade restores it", async ({ page }) => {
  await ctx(page);
  const before = await balance(page);
  const r = await create(page, trade("SALE", [qtyLine(1, 1000, { cif_fc: 100 })]));
  expect(r.status, r.text).toBe(201);
  expect(cents(await balance(page))).toBe(cents(before - 100));
  expect((await api(page, "DELETE", `trades/${(r.json as any).id}/`)).status).toBeLessThan(300);
  expect(cents(await balance(page))).toBe(cents(before));
});

test("SALE above the item's available quantity (no BOE) is rejected and persists nothing", async ({ page }) => {
  await ctx(page);
  const before = await balance(page);
  const body = trade("SALE", [qtyLine(1_000_000, 1, { cif_fc: 100 })]);
  const r = await create(page, body);
  expect(r.status, r.text).toBe(400);
  expect(((await api(page, "GET", `trades/?search=${body.invoice_number}`)).json as any).results).toHaveLength(0);
  expect(cents(await balance(page))).toBe(cents(before));
});

test("a trade with no lines is rejected", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", []));
  expect(r.status, r.text).toBe(400);
});

for (const [label, line] of [
  ["negative quantity", qtyLine(-5, 10)],
  ["negative rate", qtyLine(5, -10)],
  ["negative percentage", cifLine(1000, -5)],
  ["negative cif_fc on a sale", qtyLine(1, 10, { cif_fc: -100 })],
] as const) {
  test(`invalid input is rejected without persisting: ${label}`, async ({ page }) => {
    await ctx(page);
    const before = await balance(page);
    const body = trade(label.includes("sale") ? "SALE" : "PURCHASE", [line]);
    const r = await create(page, body);
    const after = await balance(page);
    console.log("TRADE_INVALID", label, r.status, "balance", before, "->", after);
    expect(r.status, r.text.slice(0, 200)).toBeGreaterThanOrEqual(400);
    expect(cents(after)).toBe(cents(before));
  });
}

test("duplicate invoice number from the same supplier is rejected", async ({ page }) => {
  await ctx(page);
  const body = trade("PURCHASE", [qtyLine(1, 10)]);
  expect((await create(page, body)).status).toBe(201);
  const dup = await create(page, body);
  console.log("TRADE_DUP", dup.status, dup.text.slice(0, 140));
  expect(dup.status, dup.text).toBeGreaterThanOrEqual(400);
  expect(((await api(page, "GET", `trades/?search=${body.invoice_number}`)).json as any).results).toHaveLength(1);
});

test("payments: due = total - paid", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", [qtyLine(1, 5000)], { payments: [{ date: today, amount: 1200.25, note: "e2e" }, { date: today, amount: 300, note: "e2e 2" }] }));
  expect(r.status, r.text).toBe(201);
  const t: any = (await api(page, "GET", `trades/${(r.json as any).id}/`)).json;
  expect(cents(num(t.paid_or_received))).toBe(cents(1500.25));
  expect(cents(num(t.due_amount))).toBe(cents(5000 - 1500.25));
});

test("edit: changing a line quantity recomputes subtotal, roundoff and total", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", [qtyLine(250.5, 33.33)]));
  expect(r.status, r.text).toBe(201);
  const t: any = r.json;
  const upd = await api(page, "PATCH", `trades/${t.id}/`, { lines: [{ ...t.lines[0], qty_kg: 100, amount_inr: 0 }] } /* 0 asks the server to recompute, as the form does */);
  console.log("TRADE_EDIT", upd.status, upd.status < 300 ? JSON.stringify(totals(upd.json)) : upd.text.slice(0, 200));
  expect(upd.status, upd.text).toBeLessThan(300);
  const after: any = (await api(page, "GET", `trades/${t.id}/`)).json;
  expect(totals(after)).toEqual({ sub: 333300, round: 0, total: 333300 }); // 100 x 33.33
});

test("paired create: auto_create_paired builds a counterpart with the same total", async ({ page }) => {
  await ctx(page);
  const r = await create(page, trade("PURCHASE", [qtyLine(250.5, 33.33)], { auto_create_paired: true }));
  expect(r.status, r.text).toBe(201);
  const t: any = (await api(page, "GET", `trades/${(r.json as any).id}/`)).json;
  expect(t.counterpart, "no counterpart created").toBeTruthy();
  const cp: any = (await api(page, "GET", `trades/${t.counterpart.id ?? t.counterpart}/`)).json;
  expect(cp.direction).toBe("SALE");
  expect(totals(cp)).toEqual(totals(t));
});
