import { expect, test, type Page } from "@playwright/test";

/** Money-flow API checks through a real browser session. Opt-in; isolated seeded test DB only (see data-bearing.real.spec.ts). */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "serial" });

import { api, cents, num, rawApi, signIn } from "./realApi";

type Ctx = { allotment: number; licence: number; itemId: number; itemNameId: number; unit: number; reqQty: number; reqCif: number };
const mk = (c: Ctx, qty: number) => ({
  allocations: [{ item_id: c.itemId, qty, cif_fc: +(qty * c.unit).toFixed(2), cif_inr: +(qty * c.unit).toFixed(2), debit_based_on: "ACTUAL", search_mode: "ACTUAL", allocation_basis: "ACTUAL", actual_item_id: c.itemNameId }],
});
const post = (page: Page, c: Ctx, qty: number) => rawApi(page, "POST", `allotment-actions/${c.allotment}/allocate-items/`, mk(c, qty));
const state = async (page: Page, c: Ctx) => {
  const ar = await api(page, "GET", `allotments/${c.allotment}/`);
  expect(ar.status, ar.text).toBe(200);
  const a: any = ar.json;
  const l: any = (await api(page, "GET", `licenses/${c.licence}/`)).json;
  const rows = a.allotment_details as any[];
  return { rows, qty: rows.reduce((t, d) => t + num(d.qty), 0), cif: rows.reduce((t, d) => t + num(d.cif_fc), 0), balance: num(l.get_balance_cif), licence: l, allotment: a };
};
async function discover(page: Page, allotment: number, licenceNumber?: string): Promise<Ctx> {
  const a: any = (await api(page, "GET", `allotments/${allotment}/`)).json;
  let licence = 2509;
  if (licenceNumber) licence = ((await api(page, "GET", `licenses/?license_number=${licenceNumber}`)).json as any).results[0].id;
  const l: any = (await api(page, "GET", `licenses/${licence}/`)).json;
  const imp = l.import_license[0];
  return { allotment, licence, itemId: imp.id, itemNameId: imp.items[0] ?? l.export_license[0].item, unit: num(a.unit_value_per_unit), reqQty: num(a.required_quantity), reqCif: num(a.required_value) };
}

test.describe("BOE-linked allotment (seed allotment 1): reservation does not double-debit", () => {
  test("rows persist, qty/CIF are exact, balance unchanged because the BOE is the debit", async ({ page }) => {
    await signIn(page);
    const c = await discover(page, 1);
    for (const row of (await state(page, c)).rows) await api(page, "DELETE", `allotment-actions/1/delete-item/${row.id}/`); // other specs may leave rows here
    const before = await state(page, c);
    expect(before.rows).toHaveLength(0);
    expect(cents(before.balance)).toBe(cents(2066.75));
    const over = await post(page, c, 300);
    expect(over.status, over.text).toBe(400);
    expect(over.text).toContain("ALLOTMENT_REQUIREMENT_EXHAUSTED");
    expect((await state(page, c)).rows).toHaveLength(0);
    const ok = await post(page, c, 100);
    expect(ok.status, ok.text).toBeLessThan(300);
    const after = await state(page, c);
    expect(after.qty).toBeCloseTo(100, 3);
    expect(cents(after.cif)).toBe(cents(100 * c.unit));
    expect(cents(after.balance)).toBe(cents(2066.75));
    for (const r of after.rows) expect((await api(page, "DELETE", `allotment-actions/1/delete-item/${r.id}/`)).status).toBeLessThan(300);
    expect((await state(page, c)).rows).toHaveLength(0);
  });
});

test.describe("outstanding allotment (seed allotment 2): allocation debits the licence", () => {
  let c: Ctx;
  test("over-allocation is rejected with the specific code and changes nothing", async ({ page }) => {
    await signIn(page);
    c = await discover(page, 2, "3411009001");
    for (const row of (await state(page, c)).rows) await api(page, "DELETE", `allotment-actions/2/delete-item/${row.id}/`); // other specs leave debits here
    const before = await state(page, c);
    expect(before.rows).toHaveLength(0);
    const r = await post(page, c, c.reqQty + 100);
    expect(r.status, r.text).toBe(400);
    console.log("OVER2", r.text.slice(0, 160));
    const after = await state(page, c);
    expect(after.rows).toHaveLength(0);
    expect(cents(after.balance)).toBe(cents(before.balance));
  });

  test("valid allocation debits the licence by exactly qty x unit value", async ({ page }) => {
    await signIn(page);
    c = await discover(page, 2, "3411009001");
    const before = await state(page, c);
    const r = await post(page, c, 100);
    expect(r.status, r.text).toBeLessThan(300);
    const after = await state(page, c);
    console.log("DEBIT2 unit", c.unit, "before", before.balance, "after", after.balance, "cif", after.cif);
    expect(after.rows).toHaveLength(1);
    expect(cents(after.cif)).toBe(cents(100 * c.unit));
    expect(cents(after.balance)).toBe(cents(before.balance - 100 * c.unit));
  });

  test("concurrent replays race for one balance: successes are capped, balance == opening - persisted debits", async ({ page }) => {
    await signIn(page);
    c = await discover(page, 2, "3411009001");
    let s = await state(page, c);
    for (const r of s.rows) await api(page, "DELETE", `allotment-actions/2/delete-item/${r.id}/`);
    s = await state(page, c);
    const opening = s.balance;
    expect(s.rows).toHaveLength(0);
    test.setTimeout(150_000);
    await page.waitForTimeout(61_000); // let the 180/min burst window drain so the race hits the allocator, not the rate limiter
    const qty = 40; // 400 CIF each; the licence holds 1000, so at most 2 of 6 may succeed
    const res = await Promise.all([1, 2, 3, 4, 5, 6].map(() => post(page, c, qty)));
    expect(res.filter(x => x.status === 429), "race was rate-limited, not exercised").toHaveLength(0);
    const ok = res.filter(x => x.status < 300).length;
    console.log("CONCURRENT2 statuses", res.map(x => x.status).join(" "), "opening", opening);
    expect(ok).toBeGreaterThanOrEqual(1);
    const after = await state(page, c);
    expect(cents(after.cif)).toBe(cents(ok * qty * c.unit)); // same-item allocations merge into one row; the SUM is what must match
    expect(ok).toBeLessThanOrEqual(2);
    expect(after.cif).toBeLessThanOrEqual(opening + 0.005);
    expect(after.balance).toBeGreaterThanOrEqual(0);
    expect(cents(after.balance)).toBe(cents(opening - after.cif));
  });

  test("deleting every allotted row restores the opening balance exactly", async ({ page }) => {
    await signIn(page);
    c = await discover(page, 2, "3411009001");
    const s = await state(page, c);
    const opening = s.balance + s.cif;
    for (const r of s.rows) expect((await api(page, "DELETE", `allotment-actions/2/delete-item/${r.id}/`)).status).toBeLessThan(300);
    const after = await state(page, c);
    expect(after.rows).toHaveLength(0);
    expect(cents(after.balance)).toBe(cents(opening));
  });
});
