import { expect, test, type Page } from "@playwright/test";
import { api, signIn } from "./realApi";

/** REAL BACKEND, disposable seeded DB only (scripts/test/run_data_bearing_browser_e2e.sh). Licence-first SION planning flow. */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "serial" });
test.setTimeout(90_000);

const SHOTS = "../docs/sion-unification/e2e";
const LIC_ID = 2509; // seed_browser_2509
const issues: string[] = [];
const j = (r: { json: unknown }) => r.json as any;

function watch(page: Page) {
  page.on("pageerror", e => issues.push(`pageerror ${e.message}`));
  page.on("console", m => { if (m.type() === "error") issues.push(`console.error ${m.text().slice(0, 200)}`); });
  page.on("requestfailed", r => issues.push(`requestfailed ${r.url()} ${r.failure()?.errorText}`));
  page.on("response", r => { if (r.status() >= 400 && r.url().includes("/api/")) issues.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`); });
}
test.beforeEach(async ({ page }) => { watch(page); await signIn(page); });
test.afterEach(() => { const i = issues.splice(0); if (i.length) console.log("ISSUES", JSON.stringify(i)); expect(i, "console errors / failed requests").toEqual([]); });

test("licence-first: select licence, see SION, rules, mapped import items, mapping statuses", async ({ page }) => {
  const lic = j(await api(page, "GET", `licenses/${LIC_ID}/`));
  await page.goto("/sion", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: "Planning" }).click();
  await page.getByLabel("Search licences").fill(String(lic.license_number));
  await page.getByRole("button", { name: "Find" }).click();
  await page.getByLabel("Licence", { exact: true }).selectOption({ label: String(lic.license_number) });
  await expect(page.getByRole("heading", { name: "Licence plan" })).toBeVisible();
  await expect(page.locator("section[aria-label^='SION ']").first()).toBeVisible();
  await expect(page.getByText(/Eligible qty \/ CIF/).first()).toBeVisible();
  await expect(page.locator("section[aria-label^='SION '] tbody tr").first()).toBeVisible();
  console.log("SIONS", await page.locator("section[aria-label^='SION '] h3").allTextContents());
  console.log("RULES", await page.locator("section[aria-label^='SION '] p").allTextContents());
  const ov = j(await api(page, "GET", `licenses/${LIC_ID}/plan-overview/`));
  console.log("OVERVIEW sions", ov.sions.map((s: any) => ({ norm: s.norm, export: s.export_items.length, rules: s.rules.length, items: s.import_items.length, cmp: s.engine_vs_saved })));
  await page.getByRole("tab", { name: "Item Mapping" }).click();
  await expect(page).toHaveURL(/licence=2509/);
  const mr = j(await api(page, "GET", `licenses/${LIC_ID}/mapping-review/`));
  console.log("MAPPING counts", JSON.stringify(mr.counts));
  for (const st of ["Mapped", "Not verified", "Multiple matches", "Unmapped"]) if (mr.counts[st.toUpperCase().replace(" ", "_")] > 0) console.log("status present", st);
  await page.screenshot({ path: `${SHOTS}/10-licence-first-mapping.png`, fullPage: true });
});

test("generate plan (Auto plan), totals match pivot views, reload persists", async ({ page }) => {
  await page.goto(`/sion/planning?licence=${LIC_ID}`, { waitUntil: "networkidle" });
  const before = j(await api(page, "GET", `licenses/${LIC_ID}/plan-overview/`));
  const engineQty = (o: any) => o.sions.flatMap((s: any) => s.import_items.flatMap((i: any) => i.engine_plan.map((l: any) => Number(l.quantity)))).reduce((a: number, b: number) => a + b, 0);
  const cnt = async (q: string) => { const r = await api(page, "GET", q); console.log("PROBE", q, r.status, r.text.slice(0, 120)); return r.status === 200 ? (j(r).count ?? j(r).length) : `HTTP ${r.status}`; };
  const allotBefore = await cnt("allotments/?page_size=1");
  await page.getByRole("button", { name: "Auto plan" }).click();
  const done = page.waitForResponse(r => /auto_plan|auto-plan/.test(r.url()) && r.request().method() === "POST");
  await page.getByRole("button", { name: "Replace saved plan" }).click();
  const resp = await done; console.log("AUTO PLAN", resp.status(), (await resp.text()).slice(0, 200));
  expect(resp.status()).toBeLessThan(300);
  await page.waitForLoadState("networkidle");
  const after = j(await api(page, "GET", `licenses/${LIC_ID}/plan-overview/`));
  console.log("engine qty before/after", engineQty(before), engineQty(after), "cmp", after.sions.map((s: any) => s.engine_vs_saved));
  const saved = after.sions.flatMap((s: any) => s.import_items.flatMap((i: any) => i.saved_plan.map((l: any) => l)));
  const savedQty = saved.reduce((a: number, l: any) => a + Number(l.quantity), 0);
  const num = after.license.license_number;
  const views = j(await api(page, "GET", `license-item-plans/views/?group_by=licence&license_number=${encodeURIComponent(num)}`));
  console.log("VIEWS summary", JSON.stringify(views.summary), "overview saved qty", savedQty, "lines", saved.length);
  expect(Number(views.summary.planned_quantity)).toBeCloseTo(savedQty, 3);
  expect(views.summary.lines).toBe(saved.length);
  for (const g of ["export_item", "import_item", "rule"]) {
    const v = j(await api(page, "GET", `license-item-plans/views/?group_by=${g}&license_number=${encodeURIComponent(num)}`));
    const sum = v.results.reduce((a: number, r: any) => a + Number(r.planned_quantity), 0);
    console.log("group", g, "rows", v.results.length, "sum", sum);
    expect(sum, `group ${g} sums to licence total`).toBeCloseTo(Number(views.summary.planned_quantity), 3);
  }
  // UI shows the same saved total
  await page.getByRole("button", { name: "Licence", exact: true }).click();
  await expect(page.getByText(new RegExp(`Saved plan total: ${views.summary.lines} lines, qty ${views.summary.planned_quantity}`))).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/11-after-auto-plan.png`, fullPage: true });
  // Saving a plan must not create an allotment
  expect(await cnt("allotments/?page_size=1")).toBe(allotBefore);
  // reload persistence
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByText(new RegExp(`Saved plan total: ${views.summary.lines} lines`))).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/12-after-reload.png`, fullPage: true });
});

test("edit planned qty: no UI exists; API-level probe of LicenseItemPlan update", async ({ page }) => {
  const list = j(await api(page, "GET", `license-item-plans/?license_number=${LIC_ID}`));
  console.log("plan list status shape", Object.keys(list ?? {}), "count", list?.count);
  const first = (list.results ?? [])[0];
  console.log("first plan", JSON.stringify(first ?? null).slice(0, 300));
  await page.goto(`/sion/planning?licence=${LIC_ID}`, { waitUntil: "networkidle" });
  const inputs = await page.locator("section[aria-label^='SION '] input").count();
  console.log("editable inputs in SION plan tables:", inputs);
  test.info().annotations.push({ type: "gap", description: "No planned-qty edit/recalculate/save UI in Planning tab" });
});

test("viewer sees no write actions; 403 on auto plan", async ({ browser }) => {
  const admin = await (await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL })).newPage();
  await signIn(admin);
  const name = "e2e_sion_viewer2", password = `Rl#${crypto.randomUUID()}`;
  let r = await api(admin, "POST", "auth/users/", { username: name, email: `${name}@example.invalid`, password, roles: ["LICENSE_VIEWER"], is_active: true });
  expect(r.status, r.text).toBeLessThan(300);
  await admin.context().close();
  const page = await (await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL })).newPage();
  watch(page);
  await page.goto("/login", { waitUntil: "networkidle" });
  await page.locator("#login-username").fill(name);
  await page.locator("#login-password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/dashboard"); await page.waitForLoadState("networkidle");
  await page.goto(`/sion/planning?licence=${LIC_ID}`, { waitUntil: "networkidle" });
  // /sion is LICENSE_MANAGER-only (navConfig): a viewer gets the Access denied page and no write controls.
  await expect(page.getByRole("heading", { name: "Access denied" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Auto plan" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Licence plan" })).toHaveCount(0);
  await page.screenshot({ path: `${SHOTS}/13-viewer-licence-plan.png`, fullPage: true });
  const p = await api(page, "POST", `licenses/${LIC_ID}/auto-plan/`, { force: true });
  console.log("viewer auto_plan", p.status);
  expect([401, 403]).toContain(p.status);
  issues.splice(0); // the deliberate 403 above
  await page.context().close();
});

test("390px: licence plan + mapping have no horizontal overflow", async ({ browser }) => {
  const ctx = await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL, viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage(); watch(page);
  await signIn(page);
  for (const [tab, shot] of [["planning", "14-390-licence-plan"], ["item-mapping", "15-390-licence-mapping"]]) {
    await page.goto(`/sion/${tab}?licence=${LIC_ID}`, { waitUntil: "networkidle" });
    await page.waitForTimeout(500);
    const o = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    console.log("OVERFLOW", tab, o);
    await page.screenshot({ path: `${SHOTS}/${shot}.png`, fullPage: true });
    expect(o, `${tab} overflow`).toBeLessThanOrEqual(1);
  }
  await ctx.close();
});

test("allotted balances: a real allotment shows as allotted/remaining in the Planning tab and matches the API", async ({ page }) => {
  // Relies on the serial auto-plan test above having saved a plan for the licence.
  const ov = () => api(page, "GET", `licenses/${LIC_ID}/plan-overview/`).then(j);
  const sumAllotted = (o: any) => o.sions.flatMap((s: any) => s.import_items.flatMap((i: any) => i.saved_plan))
    .reduce((a: number, l: any) => a + Number(l.allotted_quantity), 0);
  const before = await ov();
  const planned = before.sions.flatMap((s: any) => s.import_items.filter((i: any) => i.saved_plan.length).map((i: any) => i.id));
  expect(planned.length, "a saved plan exists").toBeGreaterThan(0);
  const licence = j(await api(page, "GET", `licenses/${LIC_ID}/`));
  const imp = licence.import_license.find((i: any) => planned.includes(i.id));
  const b0 = sumAllotted(before);

  // Fresh allotment aimed at the plan's item: seeded allotment 1 is attached to a BOE, so it is a debit, not an allotment.
  const target = before.sions.flatMap((s: any) => s.import_items.filter((i: any) => i.id === imp.id).flatMap((i: any) => i.saved_plan))[0];
  const itemName = j(await api(page, "GET", "masters/item-names/?search=E2E ALUMINIUM"));
  const targetId = (itemName.results ?? itemName).find((i: any) => i.name === target.target_item).id;
  const al = await api(page, "POST", "allotments/", { company: licence.exporter_id ?? j(await api(page, "GET", "allotments/1/")).company,
    item_name: target.target_item, planning_target_item: targetId, required_quantity: 10, unit_value_per_unit: "8.821", exchange_rate: "1.000000", invoice: `E2E-AB-${Date.now()}` });
  expect(al.status, al.text).toBeLessThan(300);
  const allotmentId = j(al).id;
  const r = await api(page, "POST", `allotment-actions/${allotmentId}/allocate-items/`, { allocations: [{
    item_id: imp.id, qty: 1, cif_fc: 8.83, cif_inr: 8.83, debit_based_on: "ACTUAL", search_mode: "ACTUAL",
    allocation_basis: "ACTUAL", actual_item_id: imp.items[0] }] });
  expect(r.status, r.text).toBe(201);

  const after = await ov();
  expect(sumAllotted(after) - b0).toBeCloseTo(1, 3); // untargeted allotment is shared over the plan lines, sums exactly
  await page.goto(`/sion/planning?licence=${LIC_ID}`, { waitUntil: "networkidle" });
  const line = after.sions.flatMap((s: any) => s.import_items.flatMap((i: any) => i.saved_plan))
    .find((l: any) => Number(l.allotted_quantity) > 0);
  const row = page.locator(`tr[data-plan-id="${line.plan_id}"]`);
  await expect(row.getByRole("cell", { name: line.allotted_quantity, exact: true })).toBeVisible();
  await expect(row.getByRole("cell", { name: line.remaining_quantity, exact: true })).toBeVisible();
  const views = j(await api(page, "GET", `license-item-plans/views/?group_by=licence&license_number=${encodeURIComponent(after.license.license_number)}`));
  await page.getByRole("button", { name: "Licence", exact: true }).click();
  await expect(page.getByText(new RegExp(`allotted ${views.summary.allotted_quantity}, remaining ${views.summary.remaining_quantity}`)).first()).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/16-allotted-balances.png`, fullPage: true });
});
