import { expect, test } from "@playwright/test";
import { api, cents, num, signIn } from "./realApi";

/** BOE debit checks through a real browser session. Opt-in; isolated seeded test DB only. Run with --workers=1. */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "default" }); // not serial: report every result; order is file order with --workers=1

const LICENCE = 2509; // seed credit 2066.75, no BOE rows
const OPENING = 2066.75;
const IMPORT_QTY_OPENING = 499; // seed import item quantity 500 less 1 consumed by the seed ledger rows; only deltas matter
const RATE = 83.5;
type P = import("@playwright/test").Page;
let itemId = 0; let company = 0; let port = 0; // re-discovered by every test: a failed test restarts the worker and resets module state
const ensureCtx = async (page: P) => {
  const l: any = (await api(page, "GET", `licenses/${LICENCE}/`)).json;
  itemId = l.import_license[0].id; port = num(l.port);
  company = num(((await api(page, "GET", "allotments/1/")).json as any).company);
  expect(itemId * company * port, "context discovery failed").toBeGreaterThan(0);
};
const today = new Date().toISOString().slice(0, 10);

const body = (number: string, fc: number, qty: number, extra: object = {}) => ({
  company, port, bill_of_entry_number: number, bill_of_entry_date: today, exchange_rate: RATE, product_name: "E2E ALUMINIUM FOIL 2509",
  item_details: [{ sr_number: itemId, cif_fc: fc, cif_inr: +(fc * RATE).toFixed(2), qty }], ...extra,
});
const lic = async (page: import("@playwright/test").Page) => {
  const l: any = (await api(page, "GET", `licenses/${LICENCE}/`)).json;
  return { balance: num(l.get_balance_cif), importQty: num(l.import_license[0].available_quantity), l };
};
const find = async (page: import("@playwright/test").Page, number: string) =>
  ((await api(page, "GET", `bill-of-entries/?bill_of_entry_number=${number}`)).json as any)?.results ?? [];
const del = (page: import("@playwright/test").Page, id: number) => api(page, "DELETE", `bill-of-entries/${id}/`);

const N1 = "E2E-BOE-DEBIT-1";
const boeIdOf = async (page: P) => (await find(page, N1))[0]?.id as number;

test("baseline: licence 2509 has no debits", async ({ page }) => {
  await signIn(page);
  await ensureCtx(page);
  const { balance, importQty } = await lic(page);
  expect(cents(balance)).toBe(cents(OPENING));
  expect(importQty).toBeCloseTo(IMPORT_QTY_OPENING, 3);
});

test("create: debit of 500 FC / 50 qty lowers licence balance by exactly 500 and item qty by 50", async ({ page }) => {
  await signIn(page);
  await ensureCtx(page);
  const r = await api(page, "POST", "bill-of-entries/", body(N1, 500, 50));
  expect(r.status, r.text).toBe(201);
  expect(cents(num((r.json as any).total_fc))).toBe(cents(500));
  expect(cents(num((r.json as any).total_inr))).toBe(cents(500 * RATE)); // 41,750.00 computed independently
  const after = await lic(page);
  expect(cents(after.balance)).toBe(cents(OPENING - 500));
  expect(after.importQty).toBeCloseTo(IMPORT_QTY_OPENING - 50, 3);
});

test("duplicate create (same number/date/port) does not create a second BOE or double-debit", async ({ page }) => {
  await signIn(page);
  await ensureCtx(page);
  const r = await api(page, "POST", "bill-of-entries/", body(N1, 500, 50));
  console.log("DUP", r.status, r.text.slice(0, 160));
  expect(await find(page, N1)).toHaveLength(1);
  const after = await lic(page);
  console.log("DUP balance", after.balance);
  expect(cents(after.balance)).toBe(cents(OPENING - 500));
});

test("edit: lowering the debit to 300 FC / 30 qty returns the difference", async ({ page }) => {
  await signIn(page);
  await ensureCtx(page);
  const boeId = await boeIdOf(page);
  expect(boeId, "BOE from the create test is missing").toBeGreaterThan(0);
  const cur: any = (await api(page, "GET", `bill-of-entries/${boeId}/`)).json;
  const rowId = cur.item_details[0].id;
  const r = await api(page, "PATCH", `bill-of-entries/${boeId}/`, { item_details: [{ id: rowId, sr_number: itemId, cif_fc: 300, cif_inr: +(300 * RATE).toFixed(2), qty: 30 }] });
  expect(r.status, r.text).toBeLessThan(300);
  const after = await lic(page);
  expect(cents(after.balance)).toBe(cents(OPENING - 300));
  expect(after.importQty).toBeCloseTo(IMPORT_QTY_OPENING - 30, 3);
});

test("precision: >2dp CIF and >3dp qty are rejected (field-level), nothing persists", async ({ page }) => {
  await signIn(page);
  await ensureCtx(page);
  const before = await lic(page);
  for (const [n, fc, qty] of [["E2E-BOE-DP-CIF", 10.005, 1], ["E2E-BOE-DP-QTY", 10, 1.0005]] as const) {
    const r = await api(page, "POST", "bill-of-entries/", body(n, fc, qty));
    expect(r.status, `${n}: ${r.text}`).toBe(400);
    expect(await find(page, n)).toHaveLength(0);
  }
  expect(cents((await lic(page)).balance)).toBe(cents(before.balance));
});

for (const [label, n, fc, qty] of [["negative CIF", "E2E-BOE-NEG-CIF", -50, 5], ["negative quantity", "E2E-BOE-NEG-QTY", 50, -5]] as const) {
  test(`invalid input is rejected without persisting: ${label}`, async ({ page }) => {
    await signIn(page);
    await ensureCtx(page);
    const before = await lic(page);
    const r = await api(page, "POST", "bill-of-entries/", body(n, fc, qty));
    const after = await lic(page);
    console.log("INVALID", label, r.status, "balance", before.balance, "->", after.balance);
    for (const x of await find(page, n)) await del(page, x.id); // clean up so later tests start from the known baseline
    expect(r.status, r.text.slice(0, 200)).toBeGreaterThanOrEqual(400);
    expect(cents(after.balance)).toBe(cents(before.balance));
  });
}

test("over-balance debit (5000 FC against ~1766): accepted; reported balance goes negative (owner decision DEF-007)", async ({ page }) => {
  await signIn(page);
  await ensureCtx(page);
  const before = await lic(page);
  const r = await api(page, "POST", "bill-of-entries/", body("E2E-BOE-OVER", 5000, 10));
  console.log("OVERBALANCE", r.status, r.text.slice(0, 200));
  const after = await lic(page);
  console.log("OVERBALANCE balance", before.balance, "->", after.balance);
  if (r.status < 300) await del(page, (r.json as any).id);
  // Owner decision DEF-007: an overdrawn licence reports its true (negative) balance, exactly before - debit.
  expect(r.status, r.text.slice(0, 200)).toBeLessThan(300);
  expect(cents(after.balance)).toBe(cents(before.balance - 5000));
});

test("delete: removing the BOE restores balance and item quantity exactly", async ({ page }) => {
  await signIn(page);
  await ensureCtx(page);
  const boeId = await boeIdOf(page);
  expect(boeId, "BOE from the create test is missing").toBeGreaterThan(0);
  const r = await del(page, boeId);
  expect(r.status, r.text).toBeLessThan(300);
  expect(await find(page, N1)).toHaveLength(0);
  const after = await lic(page);
  expect(cents(after.balance)).toBe(cents(OPENING));
  expect(after.importQty).toBeCloseTo(IMPORT_QTY_OPENING, 3);
});
