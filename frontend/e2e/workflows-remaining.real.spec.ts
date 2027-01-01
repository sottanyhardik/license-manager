import { expect, test, type Page } from "@playwright/test";
import { api, signIn } from "./realApi";

/** REAL BACKEND, disposable seeded DB only (run through scripts/test/run_data_bearing_browser_e2e.sh). */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "serial" });

const issues: string[] = [];
let licId = 0;
function watch(page: Page) {
  page.on("pageerror", e => issues.push(`pageerror ${e.message}`));
  page.on("console", m => { if (m.type() === "error" && !/favicon/.test(m.text())) issues.push(`console ${m.text().slice(0, 140)}`); });
  page.on("response", r => { if (r.status() >= 500) issues.push(`${r.status()} ${new URL(r.url()).pathname}`); });
}
// react-select: open by its aria-label and take the first option (or the one matching `text`).
async function pick(page: Page, label: string, text?: string) {
  const box = page.getByRole("dialog").getByLabel(label, { exact: true }).first();
  await box.click();
  if (text) await box.fill(text);
  await page.getByRole("option", text ? { name: text } : undefined).first().click();
}
const LIC = `99${String(Date.now()).slice(-8)}`; // 10 digits, unique per run
const results = async (page: Page, path: string) => ((await api(page, "GET", path)).json as any);

test.beforeEach(async ({ page }) => { watch(page); await signIn(page); });
test.afterEach(() => { expect(issues.splice(0), "console/page errors or 5xx during the workflow").toEqual([]); });

test("licence: create in the drawer, persists, edit, cancel keeps the list", async ({ page }) => {
  await page.goto("/licenses", { waitUntil: "networkidle" });
  await page.goto("/licenses/create", { waitUntil: "networkidle" });
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  await dlg.locator("#field-license_number").fill(LIC + "XX");
  await dlg.locator("#field-license_date").fill("01-01-2026");
  await dlg.locator("#field-license_expiry_date").fill("31-12-2027");
  await dlg.locator("#field-file_number").fill("QA-FILE-1");
  await pick(page, "Select port");
  await pick(page, "Select exporter");
  await pick(page, "Select scheme code");
  await pick(page, "Select notification number");
  await pick(page, "Select purchase status");
  const save = dlg.getByRole("button", { name: /^(Create|Save)/ });
  // 1) Over-long number: the server rejects it and the drawer must stay open and tell the user.
  const bad = page.waitForResponse(r => r.url().includes("/api/licenses/") && r.request().method() === "POST");
  await save.click();
  expect((await bad).status()).toBe(400);
  await expect(dlg).toBeVisible();
  await expect(dlg.getByText(/no more than 10 characters/i).first(), "server validation error is shown to the user").toBeVisible();
  issues.length = 0; // the deliberate 400 above logs console errors
  // 2) Valid number: created, drawer closes, record is persisted.
  await dlg.locator("#field-license_number").fill(LIC);
  await dlg.locator("#field-registration_number").fill(LIC);
  const ok = page.waitForResponse(r => r.url().includes("/api/licenses/") && r.request().method() === "POST");
  await save.click();
  const r = await ok;
  console.log("LICENCE CREATE", r.status(), (await r.text()).slice(0, 200));
  expect(r.status()).toBe(201);
  await expect(dlg).toBeHidden();
  const found = await results(page, `licenses/?search=${LIC}`);
  const row = found.results.find((x: any) => x.license_number === LIC);
  expect(row).toBeTruthy();
  expect(row.license_date).toBe("01-01-2026");
  expect(row.license_expiry_date).toBe("31-12-2027");
  licId = row.id;
});

test("licence: edit in the drawer persists; closing with unsaved changes does not save", async ({ page }) => {
  await page.goto(`/licenses/${licId}/edit`, { waitUntil: "networkidle" });
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  await expect(dlg.locator("#field-file_number")).toHaveValue("QA-FILE-1");
  await dlg.locator("#field-file_number").fill("QA-FILE-2");
  const put = page.waitForResponse(r => new RegExp(`/api/licenses/${licId}/`).test(r.url()) && ["PUT", "PATCH"].includes(r.request().method()));
  await dlg.getByRole("button", { name: /^(Save|Update)/ }).click();
  const r = await put;
  expect(r.status(), (await r.text()).slice(0, 300)).toBeLessThan(300);
  expect(((await api(page, "GET", `licenses/${licId}/`)).json as any).file_number).toBe("QA-FILE-2");

  // unsaved edit then Cancel/close: nothing is sent, the stored value is unchanged
  await page.goto(`/licenses/${licId}/edit`, { waitUntil: "networkidle" });
  await dlg.locator("#field-file_number").fill("QA-NEVER-SAVED");
  let writes = 0;
  page.on("request", q => { if (["PUT", "PATCH", "POST"].includes(q.method()) && q.url().includes("/api/licenses/")) writes++; });
  const guard: string[] = [];
  page.once("dialog", d => { guard.push(d.message()); void d.accept(); }); // unsaved-changes confirm
  await page.keyboard.press("Escape");
  await expect.poll(() => guard.length, "closing a dirty drawer asks for confirmation").toBe(1);
  await expect(page).toHaveURL(/\/licenses(\?|$)/);
  expect(writes).toBe(0);
  expect(((await api(page, "GET", `licenses/${licId}/`)).json as any).file_number).toBe("QA-FILE-2");
});

const INV = `QA-ALT-${String(Date.now()).slice(-6)}`;
let altId = 0;
test("allotment: create in the drawer persists, details show it, edit persists", async ({ page }) => {
  await page.goto("/allotments/create", { waitUntil: "networkidle" });
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  await pick(page, "Select company");
  await pick(page, "Select type");
  await pick(page, "Select port");
  await dlg.locator("#field-item_name").fill("QA ITEM");
  await dlg.locator("#field-required_quantity").fill("10");
  await dlg.locator("#field-cif_fc").fill("100");
  await dlg.locator("#field-exchange_rate").fill("80");
  await dlg.locator("#field-invoice").fill(INV);
  const post = page.waitForResponse(r => /\/api\/allotments\/$/.test(r.url()) && r.request().method() === "POST");
  await dlg.getByRole("button", { name: /^Create/ }).click();
  const r = await post;
  const body = await r.text();
  console.log("ALLOTMENT CREATE", r.status(), body.slice(0, 300));
  expect(r.status(), body.slice(0, 300)).toBe(201);
  await expect(dlg).toBeHidden();
  altId = JSON.parse(body).id;
  const row = (await api(page, "GET", `allotments/${altId}/`)).json as any;
  expect(row.invoice, "created allotment is persisted").toBe(INV);
  expect(Number(row.required_quantity)).toBe(10);
  expect(Number(row.cif_inr)).toBe(8000); // 100 FC x 80 server-side

  await page.goto(`/allotments/${altId}`, { waitUntil: "networkidle" });
  await expect(page.getByText("Allotment details")).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).first().click();
  await page.getByRole("dialog").locator("#field-required_quantity").fill("12");
  const put = page.waitForResponse(q => new RegExp(`/api/allotments/${altId}/`).test(q.url()) && ["PUT", "PATCH"].includes(q.request().method()));
  await page.getByRole("dialog").getByRole("button", { name: /^(Save|Update)/ }).click();
  const u = await put;
  expect(u.status(), (await u.text()).slice(0, 300)).toBeLessThan(300);
  expect(Number(((await api(page, "GET", `allotments/${altId}/`)).json as any).required_quantity)).toBe(12);
});

test("planning: SION selection, Preview Impact, Validate, and rule create with inline validation", async ({ page }) => {
  await page.goto("/planning", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: /E2E2509/ }).click();
  await expect(page.getByRole("heading", { name: "E2E2509" })).toBeVisible();

  const preview = page.waitForResponse(r => r.url().includes("/sion-planning-rules/preview-sion/"));
  await page.getByRole("button", { name: "Preview Impact" }).click();
  expect((await preview).status(), "Preview Impact").toBe(200);
  await expect(page.getByRole("heading", { name: "Plan preview" })).toBeVisible();

  const test1 = page.waitForResponse(r => /sion-planning-rules\/\d+\/test\//.test(r.url()));
  await page.getByRole("button", { name: "Validate" }).click();
  expect((await test1).status(), "Validate (rule test)").toBe(200);

  const before = ((await results(page, "sion-planning-rules/?sion=1")).results ?? []).length;
  await page.getByRole("button", { name: "New Rule" }).click();
  const save = page.getByRole("button", { name: "Save Changes" });
  await expect(page.getByText("Rule name is required")).toBeVisible();
  await expect(save, "cannot save an invalid rule").toBeDisabled();

  await page.getByLabel("Maximum unit price").fill("5");
  await page.getByLabel("Condition 1 value").fill("QA MATCH");
  await page.getByLabel("Import item").fill("E2E");
  await page.getByRole("option", { name: "E2E REPORT MATERIAL 2509" }).click();
  // Rule name follows the chosen standard item (deliberate: it is the planning output).
  await expect(page.getByLabel("Rule name", { exact: true })).toHaveValue("E2E REPORT MATERIAL 2509");
  const post = page.waitForResponse(r => /sion-planning-rules\/$/.test(r.url()) && r.request().method() === "POST");
  await expect(save).toBeEnabled();
  await save.click();
  const r = await post;
  const body = await r.text();
  console.log("RULE CREATE", r.status(), body.slice(0, 300));
  expect(r.status(), body.slice(0, 300)).toBe(201);
  const after = (await results(page, "sion-planning-rules/?sion=1")).results;
  expect(after.length).toBe(before + 1);
  const made = after.find((x: any) => x.name === "E2E REPORT MATERIAL 2509");
  expect(made.expression.conditions[0]).toMatchObject({ value: "QA MATCH" });
  expect(Number(made.max_unit_price)).toBe(5);
});

test("item mapping: item-name edit drawer persists a change and Cancel leaves it untouched", async ({ page }) => {
  const get = async () => (await api(page, "GET", "masters/item-names/1/")).json as any;
  const orig = (await get()).display_order;
  await page.goto("/masters/item-names/1/edit", { waitUntil: "networkidle" });
  const dlg = page.getByRole("dialog");
  await expect(dlg.locator("#field-name")).toHaveValue(/Yeast/);
  await dlg.locator("#field-display_order").fill("77");
  await page.keyboard.press("Escape"); // dirty -> confirm; cancel the close, then use Cancel path below
  page.once("dialog", d => void d.dismiss());
  await dlg.getByRole("button", { name: /^Cancel/ }).click().catch(() => {});
  page.once("dialog", d => void d.accept());
  await page.goto("/masters/item-names", { waitUntil: "networkidle" });
  expect((await get()).display_order, "an abandoned edit must not save").toBe(orig);

  await page.goto("/masters/item-names/1/edit", { waitUntil: "networkidle" });
  await dlg.locator("#field-display_order").fill("77");
  const put = page.waitForResponse(r => /masters\/item-names\/1\//.test(r.url()) && ["PUT", "PATCH"].includes(r.request().method()));
  await dlg.getByRole("button", { name: /^(Save|Update)/ }).click();
  const r = await put;
  expect(r.status(), (await r.text()).slice(0, 300)).toBeLessThan(300);
  expect((await get()).display_order).toBe(77);
  await api(page, "PATCH", "masters/item-names/1/", { display_order: orig }); // restore
});

test("trade: details drawer matches the API, edit drawer opens on the record, copy-to-sale creates a linked sale", async ({ page }) => {
  const t = (await api(page, "GET", "trades/1/")).json as any;
  await page.goto("/trades/1", { waitUntil: "networkidle" });
  const dlg = page.getByRole("dialog");
  await expect(dlg.getByText(`Trade ${t.invoice_number}`)).toBeVisible();
  await expect(dlg.getByText("E2E-BOE-2509")).toBeVisible(); // linked BOE
  await expect(dlg.getByText(/₹\s?89,283/).first()).toBeVisible(); // total INR
  expect(Number(t.lines[0].amount_inr)).toBeGreaterThan(0);
  await dlg.getByRole("button", { name: "Edit this trade" }).click();
  await expect(page).toHaveURL(/\/trades\/1\/edit/);
  await expect.poll(() => page.getByRole("dialog").locator("input").evaluateAll((els, v) => els.some(e => (e as HTMLInputElement).value === v), t.invoice_number), "edit form is loaded with the record").toBe(true);

  await page.goto("/trades", { waitUntil: "networkidle" });
  const before = ((await results(page, "trades/")).count as number);
  const copy = page.waitForResponse(r => /trades\/\d+\/copy-to-sale\//.test(r.url()));
  await page.getByRole("button", { name: "Copy to Sale" }).first().click();
  await page.getByRole("alertdialog").or(page.getByRole("dialog")).getByRole("button", { name: "Proceed" }).click();
  const c = await copy;
  console.log("COPY TO SALE", c.status(), (await c.text()).slice(0, 200));
  expect(c.status()).toBeLessThan(300);
  expect(((await results(page, "trades/")).count as number)).toBe(before + 1);
});

test("invoices: licence Invoice Ledger tab loads seeded invoice rows with no errors", async ({ page }) => {
  await page.goto("/licenses/2509/overview", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: "Invoice Ledger" }).click();
  await page.waitForLoadState("networkidle");
  await expect(page.getByText(/E2E-(PURCHASE|SALE)-2509|E2E-QUEUE-2509|E2E-ALLOTMENT-2509/).first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("reconciliation: every tab in both views loads without server or console errors", async ({ page }) => {
  for (const [url, expected] of [["/reconciliation", 10], ["/reconciliation-issues", 8]] as const) {
    await page.goto(url, { waitUntil: "networkidle" });
    const n = await page.getByRole("tab").count();
    expect(n, `${url} tab count`).toBe(expected);
    for (let i = 0; i < n; i++) {
      await page.getByRole("tab").nth(i).click();
      await page.waitForLoadState("networkidle");
      expect(await page.evaluate(() => /something went wrong|application error/i.test(document.body.innerText)), `${url} tab ${i} error boundary`).toBe(false);
      if (new URL(page.url()).pathname !== url) break; // a tab that switches to the sibling view
    }
  }
});

test("reports: Item Pivot export downloads a workbook; Item Report is gated on an item, totals + pagination + export work", async ({ page }) => {
  const download = async (label: RegExp) => {
    const dl = page.waitForEvent("download", { timeout: 20_000 });
    await page.getByRole("button", { name: label }).first().click();
    const d = await dl;
    const size = (await import("node:fs")).statSync((await d.path())!).size;
    expect(d.suggestedFilename()).toMatch(/\.xlsx?$/i);
    expect(size, "export is not empty").toBeGreaterThan(2000);
    return `${d.suggestedFilename()} ${size}`;
  };
  await page.goto("/reports/item-pivot", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /E2E2509 Managed browser gate/ }).click();
  await page.getByRole("button", { name: "E2E2509" }).click();
  await page.waitForLoadState("networkidle");
  console.log("EXPORT pivot", await download(/Excel/));

  await page.goto("/reports/item-report", { waitUntil: "networkidle" });
  await expect(page.getByRole("button", { name: /Export Excel/ }), "export is disabled until there is a result").toBeDisabled();
  await page.getByLabel(/Item Names/i).first().click();
  await page.locator("[class*=select__option]", { hasText: "E2E QUEUE MATERIAL 2509" }).click();
  await page.waitForLoadState("networkidle");
  await expect(page.getByText(/1–25 of 26/)).toBeVisible();
  await expect(page.getByText("2,600.000").first(), "total quantity row").toBeVisible();
  await page.getByRole("button", { name: "Page 2" }).click();
  await expect(page.getByText(/26–26 of 26/)).toBeVisible();
  console.log("EXPORT item-report", await download(/Export Excel/));
});
