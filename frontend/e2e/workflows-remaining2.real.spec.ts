import { expect, test, type Page } from "@playwright/test";
import { api, signIn } from "./realApi";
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
const INC = `88${String(Date.now()).slice(-8)}`;
test("incentive licence: create in the drawer persists", async ({ page }) => {
  await page.goto("/incentive-licenses/create", { waitUntil: "networkidle" });
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  await pick(page, "Select license type");
  await dlg.locator("#field-license_number").fill(INC);
  await dlg.locator("#field-license_date").fill("01-01-2026"); await dlg.locator("#field-license_date").press("Tab");
  await dlg.locator("#field-license_expiry_date").fill("31-12-2027"); await dlg.locator("#field-license_expiry_date").press("Tab");
  await pick(page, "Select exporter");
  await pick(page, "Select port code");
  await dlg.locator("#field-license_value").fill("12345.50");
  const post = page.waitForResponse(r => /\/api\/incentive-licenses\/$/.test(r.url()) && r.request().method() === "POST");
  await dlg.getByRole("button", { name: /^Create/ }).click();
  const r = await post; const body = await r.text();
  console.log("INCENTIVE CREATE", r.status(), body.slice(0, 250));
  expect(r.status(), body.slice(0, 300)).toBe(201);
  const row = (await api(page, "GET", `incentive-licenses/${JSON.parse(body).id}/`)).json as any;
  expect(row.license_number).toBe(INC);
  expect(Number(row.license_value)).toBe(12345.5);
});

test("BOE: details + edit persist; empty create is rejected with a visible error", async ({ page }) => {
  const boe = ((await api(page, "GET", "trades/1/")).json as any).boes[0]; // seeded BOE linked to the seeded purchase
  expect(boe.bill_of_entry_number).toBe("E2E-BOE-2509");

  await page.goto("/bill-of-entries/create", { waitUntil: "networkidle" });
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  const bad = page.waitForResponse(r => /\/api\/bill-of-entries\/$/.test(r.url()) && r.request().method() === "POST");
  await dlg.getByRole("button", { name: /^Create/ }).click();
  const br = await bad;
  console.log("BOE EMPTY CREATE", br.status(), (await br.text()).slice(0, 200));
  expect(br.status()).toBe(400);
  await expect(dlg, "drawer stays open on a validation error").toBeVisible();
  issues.length = 0;

  await page.goto(`/bill-of-entries/${boe.id}/edit`, { waitUntil: "networkidle" });
  await expect(page.getByRole("dialog").locator("#field-bill_of_entry_number")).toHaveValue(boe.bill_of_entry_number);
  const note = `qa note ${Date.now()}`;
  await page.getByRole("dialog").locator("#field-comments").fill(note);
  const put = page.waitForResponse(r => new RegExp(`/api/bill-of-entries/${boe.id}/`).test(r.url()) && ["PUT", "PATCH"].includes(r.request().method()));
  const before = (await api(page, "GET", `licenses/2509/`)).json as any;
  await page.getByRole("dialog").getByRole("button", { name: /^(Save|Update)/ }).click();
  const r = await put;
  console.log("BOE EDIT", r.status(), (await r.text()).slice(0, 200));
  expect(r.status()).toBeLessThan(300);
  const after = (await api(page, "GET", `bill-of-entries/${boe.id}/`)).json as any;
  expect(after.comments).toBe(note);
  const lic = (await api(page, "GET", `licenses/2509/`)).json as any;
  expect(lic.balance_cif, "a comment-only edit must not move the licence balance").toBe(before.balance_cif);
});

test("ledger upload: a non-ledger file is rejected gracefully (no 5xx, error shown)", async ({ page }) => {
  await page.goto("/ledger-upload", { waitUntil: "networkidle" });
  await page.locator('input[type=file]').setInputFiles({ name: "not-a-ledger.csv", mimeType: "text/csv", buffer: Buffer.from("hello,world\n1,2\n") });
  const up = page.waitForResponse(r => /upload-ledger/.test(r.url()), { timeout: 20_000 }).catch(() => null);
  await page.getByRole("button", { name: /Upload & Process/ }).click();
  const r = await up;
  console.log("LEDGER UPLOAD", r?.status(), (await r?.text())?.slice(0, 200));
  if (r) expect(r.status()).toBeLessThan(500);
  await expect(page.getByText(/No licences were found in the uploaded file/), "user is told nothing was queued").toBeVisible();
  expect(await page.evaluate(() => /something went wrong|application error/i.test(document.body.innerText))).toBe(false);
  issues.length = 0;
});

test("item pivot: licence-number filter narrows the report, Clear restores it; notification tab and totals render", async ({ page }) => {
  await page.goto("/reports/item-pivot", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /E2E2509 Managed browser gate/ }).click();
  await page.getByRole("button", { name: "E2E2509" }).click();
  await page.getByText(/Loading E2E2509/).waitFor({ state: "hidden", timeout: 60_000 });
  const rows = () => page.locator("tbody tr").count();
  const full = await rows();
  expect(full).toBeGreaterThan(0);
  const col = (await page.locator("th").allInnerTexts()).findIndex(t => /^LICENCES$/i.test(t.trim()));
  expect(col).toBeGreaterThanOrEqual(0);
  const licences = async () => (await page.locator("tbody tr").locator(`td:nth-child(${col + 1})`).allInnerTexts()).reduce((a, t) => a + (Number(t.replace(/\D/g, "")) || 0), 0);
  const allLicences = await licences();
  expect(allLicences).toBeGreaterThan(1);

  const req = page.waitForResponse(r => /item-pivot/.test(r.url()) && r.url().includes("3411009001"), { timeout: 20_000 });
  await page.getByPlaceholder(/0311000001/).fill("3411009001");
  await page.getByPlaceholder(/0311000001/).press("Enter");
  const r = await req;
  expect(r.status()).toBe(200);
  await page.getByText(/Loading E2E2509/).waitFor({ state: "hidden", timeout: 60_000 }).catch(() => {});
  await expect.poll(licences, "filter narrows the licence count").toBeLessThan(allLicences);

  await page.getByRole("button", { name: "Clear" }).first().click();
  await page.getByText(/Loading E2E2509/).waitFor({ state: "hidden", timeout: 60_000 }).catch(() => {});
  await expect.poll(licences, "Clear restores the full report").toBe(allLicences);

  await page.getByRole("button", { name: /^Notification 2509/ }).click();
  await expect(page.locator("tbody tr").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "no page-level overflow").toBe(true);
});

test("planning: Validate shows the rule-test result (matches + conflict reason), not a zeroed plan preview", async ({ page }) => {
  await page.goto("/planning", { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: /E2E2509/ }).click();
  await page.getByRole("button", { name: "Preview Impact" }).click();
  await expect(page.getByRole("heading", { name: "Plan preview" })).toBeVisible();
  await expect(page.getByText("Matched Licenses: 27")).toBeVisible();

  const test1 = page.waitForResponse(r => /sion-planning-rules\/\d+\/test\//.test(r.url()));
  await page.getByRole("button", { name: "Validate" }).click();
  const body = await (await test1).json();
  const matched = body.results.filter((x: any) => x.matched_lines.length > 0).length;
  expect(matched).toBeGreaterThan(0);
  await expect(page.getByRole("heading", { name: /^Rule test/ })).toBeVisible();
  await expect(page.getByText(`Licences matched: ${matched}`)).toBeVisible();
  await expect(page.getByText(/No eligible licenses matched/)).toHaveCount(0);
  if (body.conflicts.length) await expect(page.getByRole("alert").getByText(body.conflicts[0].message)).toBeVisible();
});

test("license ledger: search narrows the list, sort control works, Excel download is a non-empty workbook", async ({ page }) => {
  await page.goto("/license-ledger", { waitUntil: "networkidle" });
  const cards = page.getByRole("checkbox", { name: /Select licence/ });
  const all = await cards.count();
  expect(all).toBeGreaterThan(0);

  const sort = page.locator("#ledger-sort");
  const options = await sort.locator("option").allInnerTexts();
  expect(options.length).toBeGreaterThan(1);
  const resp = page.waitForResponse(r => /license-ledger|ledger/.test(r.url()) && r.status() < 500, { timeout: 10_000 }).catch(() => null);
  await sort.selectOption({ index: options.length - 1 });
  await resp;
  await page.waitForLoadState("networkidle");
  expect(await page.evaluate(() => /something went wrong/i.test(document.body.innerText))).toBe(false);

  await page.getByPlaceholder(/License # or exporter/).fill("NOSUCHLICENCE999");
  await expect.poll(() => cards.count(), "a non-matching search empties the list").toBe(0);
  await page.getByPlaceholder(/License # or exporter/).fill("3411008090");
  await expect(page.getByRole("checkbox", { name: "Select licence 3411008090" })).toBeVisible();

  await page.getByRole("checkbox", { name: "Select licence 3411008090" }).check();
  const dl = page.waitForEvent("download", { timeout: 30_000 });
  await page.getByRole("button", { name: "Download license ledger as Excel" }).click();
  const d = await dl;
  const size = (await import("node:fs")).statSync((await d.path())!).size;
  console.log("LEDGER EXCEL", d.suggestedFilename(), size);
  expect(d.suggestedFilename()).toMatch(/\.xlsx?$/i);
  expect(size).toBeGreaterThan(2000);
});

async function viewerPage(browser: Browser, admin: Page) {
  const password = `Vw#${crypto.randomUUID()}`; // random per run, never logged
  const body = { username: "e2e_viewer_w2", email: "e2e_viewer_w2@example.invalid", password, roles: ["LICENSE_VIEWER"], is_active: true };
  const r = await api(admin, "POST", "auth/users/", body);
  expect(r.status, r.text).toBeLessThan(300);
  const page = await (await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL })).newPage();
  await page.goto("/login", { waitUntil: "networkidle" });
  await page.locator("#login-username").fill(body.username);
  await page.locator("#login-password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/dashboard");
  await page.waitForLoadState("networkidle");
  return page;
}

test("permissions: a read-only licence viewer is refused by the API on every write these workflows use", async ({ page, browser }) => {
  const v = await viewerPage(browser, page);
  const reads = ["licenses/", "licenses/2509/", "sion-planning-rules/"];
  for (const path of reads) expect((await api(v, "GET", path)).status, `viewer GET ${path}`).toBe(200);
  const writes: [string, string, unknown][] = [
    ["POST", "licenses/", { license_number: "7700000001" }],
    ["PATCH", "licenses/2509/", { file_number: "HACK" }],
    ["POST", "incentive-licenses/", { license_number: "7700000002" }],
    ["POST", "allotments/", { item_name: "x" }],
    ["POST", "bill-of-entries/", { bill_of_entry_number: "x" }],
    ["PATCH", "bill-of-entries/1/", { comments: "HACK" }],
    ["POST", "trades/1/copy-to-sale/", {}],
    ["POST", "sion-planning-rules/", { sion: 1, name: "HACK" }],
    ["POST", "sion-planning-rules/plan-sion/", { sion_id: 1 }],
    ["PATCH", "masters/item-names/1/", { display_order: 99 }],
  ];
  const leaked: string[] = [];
  for (const [m, path, b] of writes) {
    const r = await api(v, m, path, b);
    if (![401, 403, 404, 405].includes(r.status)) leaked.push(`${m} ${path} -> ${r.status}`);
  }
  expect(leaked, "writes a viewer must not be able to make").toEqual([]);
  // and nothing changed
  expect(((await api(page, "GET", "licenses/2509/")).json as any).file_number).not.toBe("HACK");
  expect(((await api(page, "GET", "bill-of-entries/1/")).json as any).comments).not.toBe("HACK");
  await v.context().close();
});
