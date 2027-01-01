import { expect, test, type Page } from "@playwright/test";
import { api, cents, num, signIn } from "./realApi";

/**
 * Item Pivot totals as RENDERED in the browser vs independent oracles. Opt-in; isolated seeded test DB only.
 * Oracles: (1) raw licence data summed here (export CIF, import quantity), (2) the Item Report (hand-verified in
 * test_pivot_trusted_totals.py) for availability, (3) exact deltas after real BOE / allotment operations.
 * One spec file per harness run (API rate limits). Run with --workers=1.
 */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "default" });

const NORM = "E2E2509";
const today = new Date().toISOString().slice(0, 10);
const BAD_TEXT = /NaN|undefined|Infinity|\[object|null/;

type Rendered = { itemNames?: string[]; cols: Record<string, number>; item: Record<string, string>; subtotal: Record<string, string>; payload: any; text: string };

const n = (s: string | undefined) => (s && s.trim() !== "" && s.trim() !== "—" ? Number(s.replace(/,/g, "")) : 0);

async function loadPivot(page: Page): Promise<Rendered> {
  await signIn(page);
  await page.goto("/reports/item-pivot", { waitUntil: "networkidle" });
  const response = page.waitForResponse(r => r.url().includes("/api/reports/item-pivot/") && r.url().includes("format=json") && r.status() === 200);
  await page.getByText(NORM, { exact: true }).first().click();
  const payload = await (await response).json();
  await page.waitForLoadState("networkidle");
  await expect(page.locator("table tbody tr").first()).toBeVisible();
  const heads: string[] = await page.locator("table thead tr").first().locator("th").allInnerTexts();
  const grab = async (rowIdx: number) => {
    const cells: string[] = await page.locator("table tbody tr").nth(rowIdx).locator("th,td").allInnerTexts();
    const offset = cells.length - heads.length; // the SUBTOTAL row spans the first columns
    const out: Record<string, string> = {};
    heads.forEach((h, i) => { const j = i + offset; if (j >= 0) out[h.trim().replace(/\s+/g, " ")] = (cells[j] ?? "").trim(); });
    return out;
  };
  // One row per distinct item (DEF-021) followed by SUBTOTAL. `item` is the per-item rows summed, so assertions that
  // compare `item` with `subtotal` check the rendered rows against the SUBTOTAL for every additive column (including
  // TOTAL CIF, which is additive only because no licence spans two items in this fixture). BALANCE CIF and UNIT PRICE
  // are not additive across items, so they are read from SUBTOTAL. LICENCES is likewise a per-item sum; the distinct
  // licence count is checked against the backend total in the baseline test.
  const rowCount = await page.locator("table tbody tr").count();
  const subtotal = await grab(rowCount - 1);
  const itemRows: Record<string, string>[] = [];
  for (let i = 0; i < rowCount - 1; i++) itemRows.push(await grab(i));
  const fmt = (v: number) => { const r = Math.round(v * 100) / 100; return r > 0 ? r.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : ""; };
  const item: Record<string, string> = { ...subtotal, ITEM: itemRows.map(r => r["ITEM"]).join(" + "), LICENCES: String(itemRows.reduce((t, r) => t + n(r["LICENCES"]), 0)) };
  for (const k of ["TOTAL CIF $", "TOTAL QTY", "ALLOTTED QTY", "ALLOTTED CIF", "DEBITED QTY", "DEBITED CIF", "BALANCE QTY", "PLAN $"]) item[k] = fmt(itemRows.reduce((t, r) => t + n(r[k]), 0));
  const text = await page.locator("main").first().innerText();
  return { itemNames: itemRows.map(r => r["ITEM"]), cols: {}, item, subtotal, payload, text };
}

/** Raw oracle: sum export CIF and import quantity over every licence on the norm, straight from the licence API. */
async function rawOracle(page: Page) {
  const list: any = (await api(page, "GET", "licenses/?page_size=200")).json;
  let cif = 0, qty = 0, count = 0;
  for (const row of list.results ?? list) {
    const l: any = (await api(page, "GET", `licenses/${row.id}/`)).json;
    if (!String(l.get_norm_class ?? "").includes(NORM)) continue;
    count += 1;
    cif += (l.export_license as any[]).reduce((t, e) => t + num(e.cif_fc), 0);
    qty += (l.import_license as any[]).reduce((t, i) => t + num(i.quantity), 0);
  }
  return { cif, qty, count };
}

async function reportAvailableQty(page: Page) {
  const rep: any = (await api(page, "GET", "reports/item-report/?min_balance=0&page_size=500")).json;
  return (rep.items as any[]).filter(r => /^(E2E|3411)/.test(String(r.license_number))).reduce((t, r) => t + num(r.available_quantity), 0);
}

const createdBoes: number[] = [];
test.afterAll(async ({ browser }) => {
  const page = await (await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL })).newPage();
  await signIn(page);
  for (const id of createdBoes) await api(page, "DELETE", `bill-of-entries/${id}/`);
  const a: any = (await api(page, "GET", "allotments/2/")).json;
  for (const d of a?.allotment_details ?? []) await api(page, "DELETE", `allotment-actions/2/delete-item/${d.id}/`);
});

const unitPrice = (r: Rendered) => n(r.item["PLAN $"]) / n(r.item["BALANCE QTY"]);

test("baseline: rendered licences, CIF and quantity equal the raw-data oracle; SUBTOTAL and unit price are arithmetically consistent", async ({ page }) => {
  const r = await loadPivot(page);
  const raw = await rawOracle(page);
  console.log("RENDERED", JSON.stringify(r.item));
  expect(n(r.item["LICENCES"])).toBe(raw.count);
  const totals = r.payload.grand_total?.item_summary_totals;
  if (totals?.license_count != null) expect(Number(totals.license_count), "distinct licences per the backend").toBe(raw.count);
  expect(cents(n(r.item["TOTAL CIF $"]))).toBe(cents(raw.cif));
  expect(n(r.item["TOTAL QTY"])).toBeCloseTo(raw.qty, 2);
  for (const k of ["TOTAL CIF $", "TOTAL QTY", "BALANCE QTY", "PLAN $"]) expect(r.subtotal[k], `SUBTOTAL ${k}`).toBe(r.item[k]);
  expect(n(r.item["UNIT PRICE (PLAN $ / BAL QTY)"])).toBeCloseTo(unitPrice(r), 2);   // 28,064.12 / 3,600 = 7.80
  expect(r.text).not.toMatch(BAD_TEXT);
});

test("rendered totals are conserved against the API cells they are built from", async ({ page }) => {
  const r = await loadPivot(page);
  const cells = (r.payload.groups as any[]).flatMap(g => (g.licenses as any[]).flatMap(l => Object.values(l.items) as any[]));
  const sum = (k: string) => cells.reduce((t, c) => t + num(c[k]), 0);
  expect(n(r.item["TOTAL QTY"])).toBeCloseTo(sum("total_qty"), 2);
  expect(n(r.item["BALANCE QTY"])).toBeCloseTo(sum("balance_qty"), 2);
  expect(cents(n(r.item["ALLOTTED CIF"]))).toBe(cents(sum("allotted_cif")));
  expect(cents(n(r.item["DEBITED CIF"]))).toBe(cents(sum("boe_used_cif")));
});

test("three distinct items render as three rows, not one row named after the first", async ({ page }) => {
  const r = await loadPivot(page);
  const names = (r.itemNames ?? []).map(x => x.replace(/^\d+\s*·\s*/, ""));   // drop the planning-priority prefix
  const apiNames = (r.payload.grand_total.item_summary as any[]).map(i => i.item_name);
  expect(apiNames).toHaveLength(3);
  expect(names).toHaveLength(3);
  // each rendered row is exactly one backend item: its name, or "CATEGORY (name)" when items share a category
  for (const name of apiNames) expect(names.filter(x => x === name || x.endsWith(`(${name})`)), `row for ${name}`).toHaveLength(1);
});

test("rendered balance quantity equals the all-notification item_summary balance in the same response", async ({ page }) => {
  test.fail(true, "DEF-014b: two different quantities share the label BALANCE QTY. The matrix column is plain availability (3,599); item_summary.balance_qty is availability minus planned qty (265 = 499 - 234; 0 = 2600 - 2600; 500), summing to 765");
  const r = await loadPivot(page);
  const summary = (r.payload.grand_total.item_summary as any[]).reduce((t, i) => t + num(i.balance_qty), 0);
  console.log("SUMMARY_BAL", n(r.item["BALANCE QTY"]), "vs item_summary", summary, JSON.stringify((r.payload.grand_total.item_summary as any[]).map(i => [i.item_name, i.total_qty, i.balance_qty, i.available_qty, i.planned_qty])));
  expect(n(r.item["BALANCE QTY"])).toBeCloseTo(summary, 2);
});

test("rendered balance quantity equals the Item Report availability (was 3,600 vs 3,599 before the peer pivot/ARO/partial-allocation work landed)", async ({ page }) => {
  const r = await loadPivot(page);
  expect(n(r.item["BALANCE QTY"])).toBeCloseTo(await reportAvailableQty(page), 2);
});

test("after a real BOE debit (500 FC / 50 qty) the rendered debit and balance move by exactly that, in step with the Item Report", async ({ page }) => {
  const before = await loadPivot(page);
  const reportBefore = await reportAvailableQty(page);
  const lic: any = (await api(page, "GET", "licenses/2509/")).json;
  const company = num(((await api(page, "GET", "allotments/1/")).json as any).company);
  const body = { company, port: num(lic.port), bill_of_entry_number: "E2E-PIVOT-RENDER", bill_of_entry_date: today, exchange_rate: 83.5, product_name: "E2E ALUMINIUM FOIL 2509",
    item_details: [{ sr_number: lic.import_license[0].id, cif_fc: 500, cif_inr: 41750, qty: 50 }] };
  const r = await api(page, "POST", "bill-of-entries/", body);
  expect(r.status, r.text).toBe(201);
  createdBoes.push((r.json as any).id);
  const after = await loadPivot(page);
  console.log("AFTER_BOE", JSON.stringify(after.item));
  expect(n(after.item["DEBITED QTY"]) - n(before.item["DEBITED QTY"])).toBeCloseTo(50, 2);
  expect(cents(n(after.item["DEBITED CIF"])) - cents(n(before.item["DEBITED CIF"]))).toBe(cents(500));
  expect(n(before.item["BALANCE QTY"]) - n(after.item["BALANCE QTY"])).toBeCloseTo(50, 2);
  expect(reportBefore - (await reportAvailableQty(page))).toBeCloseTo(50, 2);     // the report moves by the same 50
  expect(n(after.item["UNIT PRICE (PLAN $ / BAL QTY)"])).toBeCloseTo(unitPrice(after), 2);   // 28,064.12 / 3,550 = 7.91
  expect(after.subtotal["DEBITED CIF"]).toBe(after.item["DEBITED CIF"]);
  expect(after.text).not.toMatch(BAD_TEXT);
});

test("after a real partial allocation (40 qty / 400 CIF) the rendered allotted figures and balance move by exactly that", async ({ page }) => {
  const before = await loadPivot(page);
  const reportBefore = await reportAvailableQty(page);
  const lic: any = (await api(page, "GET", "licenses/?license_number=3411009001")).json;
  const licence: any = (await api(page, "GET", `licenses/${lic.results[0].id}/`)).json;
  const imp = licence.import_license[0];
  // partial on purpose: a fully consumed licence legitimately drops out of the default 200 minimum-balance view
  const r = await api(page, "POST", "allotment-actions/2/allocate-items/", { allocations: [{ item_id: imp.id, qty: 40, cif_fc: 400, cif_inr: 400, debit_based_on: "ACTUAL", search_mode: "ACTUAL", allocation_basis: "ACTUAL", actual_item_id: imp.items[0] }] });
  expect(r.status, r.text).toBe(201);
  const after = await loadPivot(page);
  console.log("AFTER_ALLOT", JSON.stringify(after.item));
  expect(n(after.item["LICENCES"])).toBe(n(before.item["LICENCES"]));
  expect(n(after.item["ALLOTTED QTY"]) - n(before.item["ALLOTTED QTY"])).toBeCloseTo(40, 2);
  expect(cents(n(after.item["ALLOTTED CIF"])) - cents(n(before.item["ALLOTTED CIF"]))).toBe(cents(400));
  expect(n(before.item["BALANCE QTY"]) - n(after.item["BALANCE QTY"])).toBeCloseTo(40, 2);
  expect(reportBefore - (await reportAvailableQty(page))).toBeCloseTo(40, 2);
  expect(n(after.item["TOTAL CIF $"])).toBe(n(before.item["TOTAL CIF $"]));          // allotting never changes the credit
});

test("a fully consumed licence drops out of the default view and the rendered totals shrink by exactly its credit and quantity", async ({ page }) => {
  const before = await loadPivot(page);
  const lic: any = (await api(page, "GET", "licenses/?license_number=3411009002")).json;
  const licence: any = (await api(page, "GET", `licenses/${lic.results[0].id}/`)).json;
  const imp = licence.import_license[0];
  const cif = num(imp.cif_fc), qty = num(imp.quantity);
  const r = await api(page, "POST", "allotment-actions/2/allocate-items/", { allocations: [{ item_id: imp.id, qty, cif_fc: cif, cif_inr: cif, debit_based_on: "ACTUAL", search_mode: "ACTUAL", allocation_basis: "ACTUAL", actual_item_id: imp.items[0] }] });
  expect(r.status, r.text).toBe(201);
  const after = await loadPivot(page);
  expect(n(before.item["LICENCES"]) - n(after.item["LICENCES"])).toBe(1);
  expect(cents(n(before.item["TOTAL CIF $"])) - cents(n(after.item["TOTAL CIF $"]))).toBe(cents(num(licence.export_license.reduce((t: number, e: any) => t + num(e.cif_fc), 0))));
  expect(n(before.item["TOTAL QTY"]) - n(after.item["TOTAL QTY"])).toBeCloseTo(qty, 2);
});

for (const vp of [{ name: "desktop-1440", width: 1440, height: 900 }, { name: "mobile-390", width: 390, height: 844 }]) {
  test(`layout at ${vp.name}: totals visible, no page-level overflow, no console or network errors`, async ({ page }, testInfo) => {
    const errors: string[] = [];
    const failed: string[] = [];
    page.on("console", m => { if (m.type() === "error" && !m.text().includes("favicon")) errors.push(m.text().slice(0, 140)); });
    page.on("response", r => { if (r.status() >= 400) failed.push(`${r.status()} ${new URL(r.url()).pathname}`); });
    await page.setViewportSize({ width: vp.width, height: vp.height });
    const r = await loadPivot(page);
    expect(r.item["TOTAL CIF $"]).toMatch(/^[\d,]+\.\d{2}$/); // thousands separator, two decimals
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
    const scroller = page.locator("[data-item-pivot-scroll-container], .overflow-x-auto").first();
    await expect(scroller).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`pivot-${vp.name}.png`), fullPage: true });
    expect(errors).toEqual([]);
    expect(failed.filter(f => !f.startsWith("429"))).toEqual([]);
  });
}

test("Excel export contains the same totals as the rendered row", async ({ page }) => {
  const r = await loadPivot(page);
  const [download] = await Promise.all([page.waitForEvent("download", { timeout: 60000 }), page.getByRole("button", { name: /excel/i }).first().click()]);
  const path = await download.path();
  const XLSX = await import("node:fs").then(fs => fs.readFileSync(path!));
  expect(XLSX.length).toBeGreaterThan(2000);
  // xlsx is a zip: shared strings and sheet XML carry the figures; check the rendered totals appear
  const { execSync } = await import("node:child_process");
  const xml = execSync(`unzip -p "${path}" xl/worksheets/sheet*.xml xl/sharedStrings.xml 2>/dev/null || true`, { maxBuffer: 64 * 1024 * 1024 }).toString();
  const totalCif = n(r.item["TOTAL CIF $"]).toFixed(2);
  const found = xml.includes(totalCif) || xml.includes(String(Number(totalCif)));
  expect(found, `workbook XML lacks total CIF ${totalCif}`).toBe(true);
});

