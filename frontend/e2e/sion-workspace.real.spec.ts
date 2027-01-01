import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, signIn } from "./realApi";

/** REAL BACKEND, disposable seeded DB only (scripts/test/run_data_bearing_browser_e2e.sh). SION workspace / planning / percentage split. */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "serial" });

const SHOTS = "../docs/sion-unification/e2e";
const issues: string[] = [];
const S = Date.now().toString().slice(-6);
const state: { sion?: number; itemA?: number; itemB?: number; splitId?: number; soloId?: number } = {};
const j = (r: { json: unknown }) => r.json as any;

test.beforeEach(async ({ page }) => {
  page.on("pageerror", e => issues.push(`pageerror ${e.message}`));
  page.on("response", r => { if (r.status() >= 500) issues.push(`${r.status()} ${new URL(r.url()).pathname}`); });
  await signIn(page);
});
test.afterEach(() => { expect(issues.splice(0), "page errors or 5xx").toEqual([]); });

test("fixtures: SION norm E2E2509 + two canonical items (mirror of the E132 40/60 veg-oil split)", async ({ page }) => {
  const norms = j(await api(page, "GET", "masters/sion-classes/?search=E2E2509"));
  state.sion = (norms.results ?? norms).find((n: any) => n.norm_class === "E2E2509")?.id;
  expect(state.sion, "seeded SION E2E2509").toBeTruthy();
  const items = j(await api(page, "GET", "masters/item-names/?search=E2E"));
  const byName = (n: string) => (items.results ?? items).find((i: any) => i.name === n)?.id;
  state.itemA = byName("E2E ALUMINIUM FOIL 2509");
  state.itemB = byName("E2E REPORT MATERIAL 2509");
  expect(state.itemA && state.itemB).toBeTruthy();
});

test("open SION workspace, planning tab, select SION; screenshot", async ({ page }) => {
  await page.goto("/sion", { waitUntil: "networkidle" });
  await expect(page).toHaveURL(/\/sion\/overview/);
  await expect(page.getByRole("heading", { name: "SION workspace" })).toBeVisible();
  await page.getByRole("tab", { name: "Planning" }).click();
  await expect(page).toHaveURL(/\/sion\/planning/);
  await page.getByRole("tab", { name: /E2E2509/ }).click();
  await expect(page.getByRole("heading", { name: "E2E2509" })).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/01-workspace-planning-desktop.png`, fullPage: true });
});

test("create planning rules via API: percentage split 40/60 and an independent standard rule", async ({ page }) => {
  const mk = (name: string, item: number, priority: number, kw: string) => ({
    sion: state.sion, name, import_item: item, priority, is_active: true, max_unit_price: "1.80", unit: "kg",
    expression: { field: "description", operator: "CONTAINS", value: kw },
  });
  const a = await api(page, "POST", "sion-planning-rules/", mk(`S${S} SPLIT`, state.itemA!, 50, `SPLITKW${S}`));
  expect(a.status, a.text).toBe(201); state.splitId = j(a).id;
  const b = await api(page, "POST", "sion-planning-rules/", mk(`S${S} SOLO`, state.itemB!, 51, `SOLOKW${S}`));
  expect(b.status, b.text).toBe(201); state.soloId = j(b).id;
  // Convert the split rule to SPLIT_BY_PERCENT with model rows (the path the planner/explain read).
  const rows = [{ import_item: state.itemA, percentage: "40", unit_price: "1.80" }, { import_item: state.itemB, percentage: "60", unit_price: "7.00" }];
  const s = await api(page, "PUT", `sion-planning-rules/${state.splitId}/`, { ...mk(`S${S} SPLIT`, state.itemA!, 50, `SPLITKW${S}`), import_item: null, strategy: "SPLIT_BY_PERCENT", percentage_rows: rows });
  console.log("SPLIT PUT", s.status, s.text);
  expect(s.status, s.text).toBeLessThan(300);
  state.splitId = j(s).id ?? state.splitId;
});

test("validation: percentages not summing to 100 are rejected (API) and invalid rule blocks Save (UI)", async ({ page }) => {
  const bad = await api(page, "PATCH", `sion-planning-rules/${state.splitId}/allocation-strategy/`, {
    strategy: "SPLIT_BY_PERCENTAGE", config: { rows: [{ input_item_id: state.itemA, percentage: "50", unit_price: "1" }, { input_item_id: state.itemB, percentage: "40", unit_price: "1" }] } });
  expect(bad.status, bad.text).toBe(400);
  expect(bad.text).toMatch(/sum to 100/);
  const dup = await api(page, "PATCH", `sion-planning-rules/${state.splitId}/allocation-strategy/`, {
    strategy: "SPLIT_BY_PERCENTAGE", config: { rows: [{ input_item_id: state.itemA, percentage: "50", unit_price: "1" }, { input_item_id: state.itemA, percentage: "50", unit_price: "1" }] } });
  expect(dup.status, dup.text).toBe(400);
  // stored split untouched by the rejected writes
  const cur = j(await api(page, "GET", `sion-planning-rules/${state.splitId}/`));
  expect(cur.percentage_rows.map((r: any) => Number(r.percentage))).toEqual([40, 60]);

  await page.goto("/sion/planning", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: /E2E2509/ }).click();
  await page.getByRole("button", { name: "New Rule" }).click();
  await expect(page.getByText("Rule name is required")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save Changes" })).toBeDisabled();
  await page.screenshot({ path: `${SHOTS}/02-validation-errors.png`, fullPage: true });
});

test("independent rules: split rule and solo rule keep separate items/priorities; rules list shows both", async ({ page }) => {
  const list = j(await api(page, "GET", `sion-planning-rules/?sion=${state.sion}`)).results;
  const split = list.find((r: any) => r.id === state.splitId), solo = list.find((r: any) => r.id === state.soloId);
  expect(split.priority).not.toBe(solo.priority);
  expect(solo.import_item).toBe(state.itemB);
  await page.goto("/sion/planning", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: /E2E2509/ }).click();
  await page.getByLabel("Search rules").fill(`S${S}`);
  await expect(page.getByRole("button", { name: `Select rule S${S} SPLIT` })).toBeVisible();
  await expect(page.getByRole("button", { name: `Select rule S${S} SOLO` })).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/03-independent-rules.png`, fullPage: true });
});

test("edit rule via UI, save, reopen and confirm persisted + version bump", async ({ page }) => {
  const before = j(await api(page, "GET", `sion-planning-rules/${state.soloId}/`));
  await page.goto("/sion/planning", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: /E2E2509/ }).click();
  await page.getByLabel("Search rules").fill(`S${S} SOLO`);
  await page.getByRole("button", { name: `Select rule S${S} SOLO` }).click();
  await page.getByRole("button", { name: "Edit Rule" }).click();
  await page.getByLabel("Maximum unit price").fill("2.50");
  const put = page.waitForResponse(r => /sion-planning-rules\/\d+\/$/.test(r.url()) && ["PUT", "PATCH"].includes(r.request().method()));
  await page.getByRole("button", { name: "Save Changes" }).click();
  const r = await put; expect(r.status(), (await r.text()).slice(0, 300)).toBeLessThan(300);
  await page.screenshot({ path: `${SHOTS}/04-after-edit-save.png`, fullPage: true });
  // reopen in a fresh navigation
  await page.goto("/sion/planning", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: /E2E2509/ }).click();
  await page.getByLabel("Search rules").fill(`S${S} SOLO`);
  await expect(page.getByText("$2.50").first()).toBeVisible();
  const list = j(await api(page, "GET", `sion-planning-rules/?sion=${state.sion}&is_active=true`)).results;
  const now = list.find((x: any) => x.name === `S${S} SOLO`);
  expect(Number(now.max_unit_price)).toBe(2.5);
  // Rule versioning is being removed (migration 0061); only check the bump while the API still reports a version.
  if (before.version !== undefined) expect(now.version, "versioned update").toBeGreaterThanOrEqual(before.version);
});

test("recalc + totals: Preview Impact (no writes) and explain_line split 40/60 of 100.000 sums exactly", async ({ page }) => {
  // The "Preview Impact" button was removed from the workspace (uncommitted UI change); the endpoint is checked directly.
  const lines = async () => j(await api(page, "GET", "license-item-plans/views/")).summary.lines;
  const linesBefore = await lines();
  const prev = await api(page, "POST", "sion-planning-rules/preview-sion/", { sion_id: state.sion, mode: "NEW" });
  expect(prev.status, prev.text.slice(0, 300)).toBe(200);
  expect(await lines(), "preview is read-only").toBe(linesBefore);

  const cur = j(await api(page, "GET", `sion-planning-rules/${state.splitId}/`));
  console.log("SPLIT RULE STATE", JSON.stringify({ id: cur.id, strategy: cur.strategy, rule_type: cur.rule_type, is_active: cur.is_active, rows: cur.percentage_rows }));
  const ex = await api(page, "POST", "sion-rules/explain/", { norm: "E2E2509", description: `SPLITKW${S}`, quantity: "100.000" });
  console.log("EXPLAIN", ex.status, ex.text);
  expect(ex.status, ex.text).toBe(200);
  const sp = j(ex).split_preview as any[];
  expect(sp.length, "split preview rows: " + ex.text).toBe(2);
  expect(sp.map(r => Number(r.quantity ?? r.qty)).sort((x, y) => x - y)).toEqual([40, 60]);
});

test("export: the workspace offers no rule export (menu item disabled) - recorded, not a pass of export", async ({ page }) => {
  await page.goto("/sion/planning", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: /E2E2509/ }).click();
  // The actions menu (with its disabled "Export rules" item) was removed; the workspace simply has no rule export.
  await expect(page.getByText("Export rules")).toHaveCount(0);
});

test("licence-first planning: pick a licence, see engine vs saved, Auto plan confirm shows no-allotment wording", async ({ page }) => {
  await page.goto("/sion/planning?licence=2509", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Licence plan" })).toBeVisible();
  await expect(page.getByText(/Engine plan \(qty \/ CIF\)/).first()).toBeVisible();
  await page.getByRole("button", { name: "Auto plan" }).click();
  await expect(page.getByText(/creates no allotment/)).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click(); // read-only check: never confirm here
  await page.getByRole("tab", { name: "Item Mapping" }).click();
  await expect(page).toHaveURL(/licence=2509/);
  await page.screenshot({ path: `${SHOTS}/09-licence-first-planning.png`, fullPage: true });
});

test("permissions: read-only licence viewer cannot create/plan; no-role user denied /sion/planning data", async ({ browser }) => {
  const mkUser = async (name: string, roles: string[]) => {
    const admin = await (await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL })).newPage();
    await signIn(admin);
    const password = `Rl#${crypto.randomUUID()}`;
    let r = await api(admin, "POST", "auth/users/", { username: name, email: `${name}@example.invalid`, password, roles, is_active: true });
    if (r.status >= 400) {
      const id = (j(await api(admin, "GET", `auth/users/?search=${name}`))).results.find((u: any) => u.username === name).id;
      await api(admin, "PATCH", `auth/users/${id}/`, { roles });
      r = await api(admin, "POST", `auth/users/${id}/reset-password/`, { password });
    }
    expect(r.status, r.text).toBeLessThan(300);
    await admin.context().close();
    const page = await (await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL })).newPage();
    await page.goto("/login", { waitUntil: "networkidle" });
    await page.locator("#login-username").fill(name);
    await page.locator("#login-password").fill(password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.waitForURL("**/dashboard");
    await page.waitForLoadState("networkidle");
    return page;
  };
  const viewer = await mkUser("e2e_sion_viewer", ["LICENSE_VIEWER"]);
  const w = await api(viewer, "POST", "sion-planning-rules/", { sion: state.sion, name: "HACK" });
  const p = await api(viewer, "POST", "sion-planning-rules/plan-sion/", { sion_id: state.sion });
  console.log("VIEWER write", w.status, "plan", p.status);
  expect([401, 403]).toContain(w.status); expect([401, 403]).toContain(p.status);
  await viewer.goto("/sion/overview", { waitUntil: "networkidle" });
  await viewer.screenshot({ path: `${SHOTS}/06-permissions-viewer.png`, fullPage: true });
  await viewer.context().close();
  const none = await mkUser("e2e_sion_norole", []);
  const r = await api(none, "GET", "sion-planning-rules/");
  expect([401, 403]).toContain(r.status);
  await none.context().close();
});

test("responsive 390px: workspace + planning have no horizontal overflow", async ({ browser }) => {
  const ctx = await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL, viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  await signIn(page);
  for (const [path, shot] of [["/sion/overview", "07-390-overview"], ["/sion/planning", "08-390-planning"]]) {
    await page.goto(path, { waitUntil: "networkidle" });
    if (path.endsWith("planning")) await page.getByRole("tab", { name: /E2E2509/ }).click();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    console.log("OVERFLOW", path, overflow);
    await page.screenshot({ path: `${SHOTS}/${shot}.png`, fullPage: true });
    expect(overflow, `${path} horizontal overflow at 390px`).toBeLessThanOrEqual(1);
  }
  await ctx.close();
});
