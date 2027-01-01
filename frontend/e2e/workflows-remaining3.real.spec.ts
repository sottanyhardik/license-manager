import { expect, test, type Page } from "@playwright/test";
import { api, signIn } from "./realApi";
import { installFakeDirectoryPicker, savedPackageFiles } from "./fakeDirectoryPicker";
import { type Browser } from "@playwright/test";

/** REAL BACKEND, disposable seeded DB only (run through scripts/test/run_data_bearing_browser_e2e.sh). */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "serial" });

const issues: string[] = [];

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

const BOE_NO = `QA-BOE-${String(Date.now()).slice(-7)}`;
test("BOE: create with a licence item in the drawer debits exactly that CIF; delete restores it", async ({ page }) => {
  const bal = async (id: number) => Number(((await api(page, "GET", `licenses/${id}/`)).json as any).balance_cif);
  await page.goto("/bill-of-entries/create", { waitUntil: "networkidle" });
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  await dlg.locator("#field-bill_of_entry_number").fill(BOE_NO);
  await dlg.locator("#field-bill_of_entry_date").fill("01-01-2027");
  await dlg.locator("#field-bill_of_entry_date").press("Tab");
  await pick(page, "Select company");
  await pick(page, "Select port");
  await dlg.locator("#field-exchange_rate").fill("80");
  await dlg.getByRole("button", { name: "Add Item" }).click();
  // pick a licence item (async search)
  const item = dlg.getByLabel(/Select License Item/i).first();
  await item.click();
  await item.fill("3411009005");
  await page.locator("[class*=select__option]").first().click();
  await dlg.locator("#nested-item_details-0-cif_fc").fill("50");
  await dlg.locator("#nested-item_details-0-cif_inr").fill("4000");
  await dlg.locator("#nested-item_details-0-qty").fill("5");

  const post = page.waitForResponse(r => /\/api\/bill-of-entries\/$/.test(r.url()) && r.request().method() === "POST");
  // the licence is only known after the item is chosen; read balance just before saving
  const lic = await results(page, "licenses/?search=3411009005");
  const licId = lic.results[0].id;
  const before = await bal(licId);
  await dlg.getByRole("button", { name: /^Create/ }).click();
  const r = await post; const body = await r.text();
  console.log("BOE CREATE", r.status(), body.slice(0, 300));
  expect(r.status(), body.slice(0, 400)).toBe(201);
  const boeId = JSON.parse(body).id;
  await expect(dlg).toBeHidden();
  expect(await bal(licId), "licence debited by exactly the BOE CIF").toBeCloseTo(before - 50, 2);

  const del = await api(page, "DELETE", `bill-of-entries/${boeId}/`);
  expect(del.status).toBeLessThan(300);
  expect(await bal(licId), "deleting the BOE restores the balance").toBeCloseTo(before, 2);
});

test("license ledger: PDF preview opens a real PDF; package download runs through the worker and saves PDFs", async ({ page, context }) => {
  await installFakeDirectoryPicker(page);
  await page.goto("/license-ledger", { waitUntil: "networkidle" });
  await page.getByRole("checkbox", { name: "Select licence 3411008090" }).check();

  const pdfResp = page.waitForResponse(r => r.url().includes("/api/license-ledger/export/"));
  const popup = context.waitForEvent("page");
  await page.getByRole("button", { name: "Preview license ledger as PDF" }).click();
  const pr = await pdfResp;
  expect(pr.status()).toBe(200);
  expect(pr.headers()["content-type"]).toContain("application/pdf");
  expect((await pr.body()).subarray(0, 4).toString(), "body is a PDF").toBe("%PDF");
  await (await popup).close();

  await page.getByRole("button", { name: "Choose destination folder and start package download" }).click();
  const names = await savedPackageFiles(page);
  console.log("PACKAGE FILES", names);
  expect(names.length).toBeGreaterThan(0);
  expect(names.some(n => /\.pdf$/i.test(n))).toBe(true);
});

test("pivot rules: list, validation, preview impact (no write), create, toggle active, delete", async ({ page }) => {
  const list = async () => ((await api(page, "GET", "pivot-category-rules/")).json as any);
  const rowsOf = (d: any) => (Array.isArray(d) ? d : d.results) as any[];
  const before = rowsOf(await list()).length;
  await page.goto("/reports/item-pivot/rules", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Pivot rules" }).first()).toBeVisible();
  expect(await page.locator("tbody tr").count()).toBeGreaterThan(5);
  for (const t of ["A3627", "C969", "Generic (all norms)"]) { await page.getByText(t, { exact: true }).first().click(); await page.waitForLoadState("networkidle"); }

  await page.getByRole("button", { name: "New rule" }).click();
  const dlg = page.getByRole("dialog");
  // empty save must be rejected (client or server) and not create anything
  await dlg.getByRole("button", { name: "Save rule" }).click();
  await page.waitForTimeout(800);
  expect(rowsOf(await list()).length, "an empty rule is not saved").toBe(before);
  await expect(dlg.getByRole("alert").first(), "the user is told why").toBeVisible();
  issues.length = 0;

  await dlg.locator("#pr-category").fill("QA COLUMN");
  await dlg.getByPlaceholder("e.g. 1513").fill("9999");
  const prev = page.waitForResponse(r => /pivot-category-rules\/preview/.test(r.url()), { timeout: 15_000 }).catch(() => null);
  await dlg.getByRole("button", { name: "Preview impact" }).click();
  const pr = await prev;
  if (pr) expect(pr.status()).toBeLessThan(500);
  expect(rowsOf(await list()).length, "preview writes nothing").toBe(before);

  const post = page.waitForResponse(r => /pivot-category-rules\/$/.test(r.url()) && r.request().method() === "POST");
  await dlg.getByRole("button", { name: "Save rule" }).click();
  const r = await post; const body = await r.text();
  console.log("PIVOT RULE CREATE", r.status(), body.slice(0, 200));
  expect(r.status(), body.slice(0, 300)).toBe(201);
  const id = JSON.parse(body).id;
  await expect(dlg).toBeHidden();
  const made = rowsOf(await list()).find((x: any) => x.id === id);
  expect(made.category ?? made.outcome_category ?? JSON.stringify(made)).toContain("QA COLUMN");

  const row = page.locator("tbody tr", { hasText: "QA COLUMN" });
  await expect(row).toBeVisible();
  const patch = page.waitForResponse(x => new RegExp(`pivot-category-rules/${id}/`).test(x.url()) && ["PATCH", "PUT"].includes(x.request().method()));
  await row.getByRole("switch").click();
  expect((await patch).status()).toBeLessThan(300);
  expect(rowsOf(await list()).find((x: any) => x.id === id).is_active).toBe(false);

  await row.getByRole("button", { name: /delete|remove/i }).click();
  const conf = page.getByRole("alertdialog").or(page.getByRole("dialog")).getByRole("button", { name: /delete|remove|proceed|confirm/i });
  const del = page.waitForResponse(x => new RegExp(`pivot-category-rules/${id}/`).test(x.url()) && x.request().method() === "DELETE");
  if (await conf.first().isVisible().catch(() => false)) await conf.first().click();
  expect((await del).status()).toBeLessThan(300);
  expect(rowsOf(await list()).length).toBe(before);
});
