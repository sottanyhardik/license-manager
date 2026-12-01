import ExcelJS from "exceljs";
import { expect, test, type Page, type Request } from "@playwright/test";

/**
 * Reports menu audit (local mock, no backend): every Reports / Licence status /
 * SION norms entry opens its page, applies its default filter, keeps the filter
 * in the URL across refresh/back/forward, sends the right API request, shows its
 * loading / empty state, stays highlighted, and respects the role gates.
 */
const baseUser = { id: 1, username: "reports.audit", first_name: "Reports", last_name: "Audit", is_superuser: false };
const MANAGER = { ...baseUser, roles: ["LICENSE_MANAGER", "REPORT_VIEWER"] };
const REPORT_VIEWER = { ...baseUser, roles: ["REPORT_VIEWER"] };
const LICENCE_VIEWER = { ...baseUser, roles: ["LICENSE_VIEWER"] };

type User = typeof MANAGER;

/** [menu label, path, page heading (null = any h1)] in menu order. */
const ENTRIES: [string, string, string | null][] = [
  ["License Downloads", "/license-ledger/download-requests", "License Download Requests"],
  ["Item Pivot Report", "/reports/item-pivot", "Item Pivot Report"],
  ["Item Report", "/reports/item-report", "Item Report"],
  ["Planned Report", "/reports/planned-report", "Planned Report"],
  ["Purchase & Profit Report", "/reports/license-purchase-profit", null],
  ["Expiring Licenses", "/reports/expiring-licenses", "Expiring Licenses Report"],
  ["Active Licenses", "/reports/active-licenses", "Active Licenses Report"],
  ["Download License", "/reports/download-license", "Download License"],
  ["SION E1 Report", "/reports/parle/sion-e1", "SION Norm E1 - Parle Report"],
  ["SION E5 Report", "/reports/parle/sion-e5", "SION Norm E5 - Parle Report"],
  ["SION E126 Report", "/reports/parle/sion-e126", "SION Norm E126 - Parle Report"],
  ["SION E132 Report", "/reports/parle/sion-e132", "SION Norm E132 - Parle Report"],
];

async function mockShell(page: Page, user: User = MANAGER, { sionDelayMs = 0 } = {}) {
  const requests: string[] = [];
  await page.addInitScript((u) => {
    localStorage.setItem("access", "reports-test-access-token");
    localStorage.setItem("refresh", "reports-test-refresh-token");
    localStorage.setItem("user", JSON.stringify(u));
  }, user);
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const url = new URL(route.request().url());
    requests.push(`${url.pathname}${url.search}`);
    if (url.pathname.endsWith("/auth/me/")) return route.fulfill({ json: user });
    if (url.pathname === "/api/licenses/active-dfia-report/") {
      if (sionDelayMs) await new Promise(resolve => setTimeout(resolve, sionDelayMs));
      return route.fulfill({ json: { groups: [] } });
    }
    // Real shape of ItemReportView / planned report (backend/apps/license/api/views/item_report.py).
    if (url.pathname === "/api/reports/item-report/products/") {
      return route.fulfill({ json: { products: [], items: [], reconciliation: { reconciled: true, metrics: {} } } });
    }
    if (/^\/api\/reports\/(item|planned)-report\/$/.test(url.pathname)) {
      return route.fulfill({ json: { items: [], total_items: 0 } });
    }
    if (/^\/api\/reports\/(expiring|active)-licenses\/$/.test(url.pathname)) {
      return route.fulfill({
        status: 200,
        contentType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        body: Buffer.from("PK-mock-xlsx"),
      });
    }
    return route.fulfill({ json: { results: [], count: 0 } });
  });
  return requests;
}

const nav = (page: Page) => page.getByRole("navigation", { name: "Main navigation" });
const reportsTrigger = (page: Page) => nav(page).getByRole("button", { name: "Reports", exact: true });
const query = (page: Page) => new URL(page.url()).searchParams;
async function menuHrefs(page: Page) {
  await reportsTrigger(page).hover();
  await expect(page.getByRole("menu")).toBeVisible();
  return page.locator('[role="menu"] a[href]').evaluateAll(as => as.map(a => a.getAttribute("href")));
}

test.describe("Reports menu — routes, highlighting, headings", () => {
  test("every remaining entry opens its own page and is highlighted", async ({ page }) => {
    test.setTimeout(90_000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockShell(page);
    await page.goto("/dashboard", { waitUntil: "networkidle" });

    const pageErrors: string[] = [];
    page.on("pageerror", error => pageErrors.push(`${new URL(page.url()).pathname}: ${error.message}`));
    expect(await menuHrefs(page)).toEqual(ENTRIES.map(([, path]) => path));

    page.on("console", msg => { if (msg.type() === "error") pageErrors.push(`${new URL(page.url()).pathname}: console: ${msg.text()}`); });
    for (const [label, path, heading] of ENTRIES) await test.step(`${label} → ${path}`, async () => {
      await reportsTrigger(page).hover();
      await page.getByRole("menuitem", { name: label, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${path.replace(/[/-]/g, "\\$&")}(\\?.*)?$`));
      const h1 = page.getByRole("heading", { level: 1 });
      if (heading) await expect(h1).toHaveText(heading);
      else await expect(h1).toBeVisible();
      await expect(reportsTrigger(page)).toHaveClass(/is-active/);
      await reportsTrigger(page).hover();
      await expect(page.getByRole("menuitem", { name: label, exact: true })).toHaveAttribute("aria-current", "page");
      await page.keyboard.press("Escape");
      await page.mouse.move(700, 850); // leave the trigger so the next hover re-opens the menu
      await expect(page.getByRole("menu")).toHaveCount(0);
      expect(pageErrors.filter(e => !e.includes("console:"))).toEqual([]);
    });
    expect(pageErrors.filter(e => !e.includes("console:"))).toEqual([]);
  });
});

test.describe("Licence status reports — default filters in the URL", () => {
  for (const [path, kind, label] of [
    ["/reports/expiring-licenses", "expiring", "Days from today"],
    ["/reports/active-licenses", "active", "Days to look back"],
  ] as const) {
    test(`${kind}: default days in URL, survives refresh, exports from the live endpoint`, async ({ page }) => {
      const requests = await mockShell(page);
      await page.goto(path, { waitUntil: "networkidle" });
      await expect.poll(() => query(page).get("days")).toBe("30");
      await expect(page.getByLabel(label)).toHaveValue("30");

      await page.getByLabel(label).fill("60");
      await expect.poll(() => query(page).get("days")).toBe("60");
      await page.reload({ waitUntil: "networkidle" });
      await expect(page.getByLabel(label)).toHaveValue("60");

      const exportRequest = page.waitForRequest((r: Request) => new URL(r.url()).pathname === `/api/reports/${kind}-licenses/`);
      await page.getByRole("button", { name: /download excel report/i }).click();
      const req = new URL((await exportRequest).url());
      expect(req.searchParams.get("format")).toBe("excel");
      expect(req.searchParams.get("days")).toBe("60");
      expect(requests.some(r => r.startsWith("/api/license/reports/"))).toBe(false);
    });
  }

  test("download-license: status + days in URL and back/forward restore them", async ({ page }) => {
    await mockShell(page);
    await page.goto("/reports/download-license", { waitUntil: "networkidle" });
    await expect.poll(() => `${query(page).get("status")}|${query(page).get("days")}`).toBe("active|365");
    const active = page.getByRole("button", { name: "Active Licenses", exact: true });
    const expiring = page.getByRole("button", { name: "Expiring Soon", exact: true });
    await expect(active).toHaveAttribute("aria-pressed", "true");

    await expiring.click();
    await expect.poll(() => query(page).get("status")).toBe("expiring");
    await expect(expiring).toHaveAttribute("aria-pressed", "true");

    await page.goBack();
    await expect.poll(() => query(page).get("status")).toBe("active");
    await expect(active).toHaveAttribute("aria-pressed", "true");
    await page.goForward();
    await expect.poll(() => query(page).get("status")).toBe("expiring");
    await expect(expiring).toHaveAttribute("aria-pressed", "true");

    await page.reload({ waitUntil: "networkidle" });
    await expect(expiring).toHaveAttribute("aria-pressed", "true");
  });
});

test.describe("SION norm reports — exact norm, URL filters, states", () => {
  for (const norm of ["E1", "E5", "E126", "E132"]) {
    test(`${norm}: requests exactly sion_norm=${norm} with default filters and shows the empty state`, async ({ page }) => {
      const requests = await mockShell(page);
      await page.goto(`/reports/parle/sion-${norm.toLowerCase()}`, { waitUntil: "networkidle" });
      await expect(page.getByText(`No records found for SION Norm ${norm}`)).toBeVisible();
      await expect.poll(() => `${query(page).get("is_expired")}|${query(page).get("is_null")}`).toBe("False|False");
      const sion = requests.filter(r => r.startsWith("/api/licenses/active-dfia-report/"));
      expect(sion).toHaveLength(1);
      const params = new URLSearchParams(sion[0].split("?")[1]);
      expect(params.get("sion_norm")).toBe(norm);
      expect(params.get("is_expired")).toBe("False");
      expect(params.get("is_null")).toBe("False");
    });
  }

  test("filters survive refresh and follow back/forward; loading state is shown", async ({ page }) => {
    const requests = await mockShell(page, MANAGER, { sionDelayMs: 600 });
    await page.goto("/reports/parle/sion-e126");
    await expect(page.getByText("Loading…")).toBeVisible();
    await expect(page.getByText("No records found for SION Norm E126")).toBeVisible();

    // The page swaps the filter card for its loading view while fetching, so click (not check) and re-query.
    await page.getByLabel("Expired").click();
    await expect.poll(() => query(page).get("is_expired")).toBe("True");
    await expect(page.getByText("No records found for SION Norm E126")).toBeVisible();
    await expect.poll(() => requests.filter(r => r.startsWith("/api/licenses/active-dfia-report/")).at(-1))
      .toBe("/api/licenses/active-dfia-report/?is_expired=True&is_null=False&sion_norm=E126");

    await page.reload();
    await expect(page.getByLabel("Expired")).toBeChecked();

    await page.goBack();
    await expect.poll(() => query(page).get("is_expired")).toBe("False");
    await expect(page.getByLabel("Active")).toBeChecked();
    await page.goForward();
    await expect.poll(() => query(page).get("is_expired")).toBe("True");
    await expect(page.getByLabel("Expired")).toBeChecked();
  });
});

test.describe("Reports menu — permissions", () => {
  test("REPORT_VIEWER sees the reports but not License Downloads (its route needs ledger roles)", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockShell(page, REPORT_VIEWER);
    await page.goto("/dashboard", { waitUntil: "networkidle" });
    const hrefs = await menuHrefs(page);
    expect(hrefs).not.toContain("/license-ledger/download-requests");
    expect(hrefs).toEqual(ENTRIES.slice(1).map(([, path]) => path));
    await page.goto("/license-ledger/download-requests");
    await expect(page).toHaveURL(/\/403$/);
  });

  test("a user without report roles has no Reports menu and is sent to 403", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockShell(page, LICENCE_VIEWER);
    await page.goto("/dashboard", { waitUntil: "networkidle" });
    await expect(reportsTrigger(page)).toHaveCount(0);
    for (const path of ["/reports/expiring-licenses", "/reports/parle/sion-e1"]) {
      await page.goto(path);
      await expect(page).toHaveURL(/\/403$/);
    }
  });
});

test("both Item Report tabs render a sticky licence-wise list on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockShell(page, MANAGER);
  const reportRequests: string[] = [];
  let masterRequests = 0;
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname === "/api/masters/item-names/") masterRequests++;
    if (/^\/api\/reports\/item-report\/(products\/)?$/.test(url.pathname)) reportRequests.push(url.pathname);
  });
  await page.addInitScript(() => {
    const timings: Record<string, number> = {};
    Object.assign(window, { itemReportRenderTimings: timings });
    new MutationObserver(() => {
      if (location.pathname !== "/reports/item-report" || !document.querySelector('table[aria-label="Licence import items"] tbody tr')) return;
      const active = document.querySelector('[role="tab"][aria-selected="true"]')?.textContent;
      const path = active?.startsWith("By product") ? "/api/reports/item-report/products/" : "/api/reports/item-report/";
      if (path in timings) return;
      const entry = performance.getEntriesByType("resource").find((resource) => new URL(resource.name).pathname === path);
      if (entry) timings[path] = Math.round(performance.now() - (entry as PerformanceResourceTiming).responseEnd);
    }).observe(document, { subtree: true, childList: true });
  });
  await page.route("**/api/item-report/available-items/", (route) => route.fulfill({ json: [{ id: 1, name: "PKO" }] }));
  await page.route("**/api/masters/item-names/?*", (route) => route.fulfill({ json: { results: [{ id: 1, name: "PKO" }] } }));
  await page.route("**/api/licenses/25/import-item-names/save/?return=changes", (route) => route.fulfill({
    json: { propagation: [{ import_item_id: 500, applied_ids: [500], conflicts: 0, overridden: 0, approval: { id: 1, version: 1, item: { id: 1, name: "PKO" } } }] },
  }));
  const items = Array.from({ length: 1000 }, (_, index) => ({
    id: index + 1,
    license_id: Math.floor(index / 20) + 1,
    license_number: String(Math.floor(index / 20) + 1).padStart(10, "0"),
    license_date: "2025-02-06",
    license_expiry_date: "2027-02-06",
    ledger_date: null,
    exporter_name: "Exporter",
    serial_number: index % 20 + 1,
    hs_code: "00123456",
    product_description: index === 1 ? "Long import description ".repeat(14).trim() : `Import item ${index + 1}`,
    total_cif: 1000.25,
    balance_cif: 500.5,
    quantity: 2.125,
    debited_quantity: 0.5,
    debited_cif: 0.15,
    available_quantity: 1.625,
    unit_price: 470.706,
    planned_cif: 3.5,
    item_names: [],
    product_keys: ["pko|E1"],
  }));
  await page.route("**/api/reports/item-report/?*", (route) => route.fulfill({ json: { items, total_items: items.length } }));
  await page.route("**/api/reports/item-report/products/?*", (route) => route.fulfill({ json: {
    items, products: [{ key: "pko|E1", item_name: "PKO", sion: "E1" }],
    reconciliation: { reconciled: true, metrics: {} },
  } }));

  await page.goto("/reports/item-report");
  const tabs = page.getByRole("tablist", { name: "Report view" });
  await expect(tabs.getByRole("tab")).toHaveText(["By product (Item Name × SION)", "By import item"]);
  const table = page.getByRole("table", { name: "Licence import items" });
  const region = page.getByRole("region", { name: "Scrollable licence item list" });

  const headers = [
    "SR NO", "DFIA NO", "EXPIRY DT", "TOTAL CIF", "BALANCE CIF", "HSN CODE", "DESCRIPTION", "ITEM NAME",
    "TOTAL QTY", "DEBITED QTY", "DEBITED CIF", "BALANCE QTY", "UNIT PRICE", "PLANNED CIF",
  ];
  for (const name of ["By product (Item Name × SION)", "By import item"]) {
    await tabs.getByRole("tab", { name, exact: true }).click();
    await expect(table.locator("tbody tr")).toHaveCount(500);
    await expect(table.getByRole("rowheader", { name: /0000000001/ })).toHaveAttribute("rowspan", "20");
    await expect(table.getByRole("rowheader", { name: /0000000001/ })).toHaveCSS("vertical-align", "top");
    await expect(table.getByRole("columnheader")).toHaveText(headers);
    await expect(table.locator("tfoot")).toHaveCount(0);
    const bounds = await region.evaluate((element) => {
      const positions = (selector: string) => [...element.querySelectorAll(selector)].map((cell) => cell.getBoundingClientRect().left);
      const headerBefore = positions("thead th");
      const groupBefore = positions("tbody:first-of-type tr:first-child [data-frozen]");
      element.scrollLeft = 80;
      const headerAfter = positions("thead th");
      const groupAfter = positions("tbody:first-of-type tr:first-child [data-frozen]");
      const delta = headerBefore.map((x, i) => Math.abs(x - headerAfter[i]));
      const groupDelta = groupBefore.map((x, i) => Math.abs(x - groupAfter[i]));
      element.scrollTop = element.scrollHeight / 2;
      element.scrollLeft = element.scrollWidth;
      return {
        delta, groupDelta,
        x: element.scrollLeft,
        y: element.scrollTop,
        headerOffset: Math.abs(element.querySelector("thead")!.getBoundingClientRect().top - element.getBoundingClientRect().top),
        viewportFits: document.documentElement.scrollWidth <= innerWidth,
      };
    });
    expect(bounds.delta.slice(0, 5).every((delta) => delta <= 1)).toBe(true);
    expect(bounds.delta.slice(5).every((delta) => delta >= 79)).toBe(true);
    expect(bounds.groupDelta).toHaveLength(5);
    expect(bounds.groupDelta.every((delta) => delta <= 1)).toBe(true);
    expect(bounds.x).toBeGreaterThan(0);
    expect(bounds.y).toBeGreaterThan(0);
    expect(bounds.headerOffset).toBeLessThanOrEqual(1);
    expect(bounds.viewportFits).toBe(true);
    await page.getByRole("button", { name: "Next page" }).click();
    await expect(table.getByText("Import item 501", { exact: true })).toBeAttached();
    expect(await region.evaluate((element) => element.scrollTop)).toBe(0);
    const totals = table.locator("tfoot tr");
    await expect(totals.locator("th, td")).toHaveText([
      "TOTAL", "", "", "50,012.50", "25,025.00", "", "", "", "2,125.00",
      "500.00", "150.00", "1,625.00", "", "3,500.00",
    ]);
    const footerDelta = await region.evaluate((element) => {
      const frozen = [...element.querySelectorAll("tfoot [data-frozen]")];
      const before = frozen.map((cell) => cell.getBoundingClientRect().left);
      element.scrollLeft = 80;
      return frozen.map((cell, i) => Math.abs(cell.getBoundingClientRect().left - before[i]));
    });
    expect(footerDelta).toHaveLength(5);
    expect(footerDelta.every((delta) => delta <= 1)).toBe(true);

    const downloadEvent = page.waitForEvent("download");
    await page.getByRole("button", { name: /Export/ }).click();
    const download = await downloadEvent;
    const workbook = new ExcelJS.Workbook();
    await workbook.xlsx.readFile((await download.path())!);
    const sheet = workbook.getWorksheet("Item Report")!;
    expect(sheet.getRow(1).values).toEqual([undefined, ...headers]);
    expect(sheet.rowCount).toBe(1002);
    expect(sheet.views[0]).toMatchObject({ state: "frozen", xSplit: 5, ySplit: 1 });
    expect(sheet.autoFilter).toBe("A1:N1001");
    expect(sheet.getCell("B2").value).toBe("0000000001");
    expect(sheet.getCell("B3").master.address).toBe("B2");
    expect(sheet.getCell("C2").value).toEqual(new Date("2027-02-06T00:00:00Z"));
    expect(sheet.getCell("C2").numFmt).toBe("dd/mm/yy");
    expect(sheet.getCell("F2").value).toBe("00123456");
    expect(sheet.getCell("G3").alignment.wrapText).toBe(true);
    expect(sheet.getCell("I2").value).toBe(2.125);
    expect(sheet.getCell("I2").numFmt).toBe("0.00");
    expect(sheet.getCell("D1002").numFmt).toBe('00","000.00');
    expect(sheet.getCell("A1002").font.bold).toBe(true);
    expect(sheet.getCell("D1002").value).toBe(50012.5);
    expect(sheet.getCell("E1002").value).toBe(25025);
    expect(sheet.getCell("I1002").value).toBe(2125);
    expect(sheet.getCell("J1002").value).toBe(500);
    expect(sheet.getCell("K1002").value).toBe(150);
    expect(sheet.getCell("L1002").value).toBe(1625);
    expect(sheet.getCell("M1002").value).toBeNull();
    expect(sheet.getCell("N1002").value).toBe(3500);

  }
  const licenceHeader = table.getByRole("columnheader", { name: "DFIA NO", exact: true });
  await licenceHeader.getByRole("button").click();
  await licenceHeader.getByRole("button").click();
  await expect(licenceHeader).toHaveAttribute("aria-sort", "descending");
  await expect(table.getByRole("rowheader").first()).toContainText("0000000050");
  await table.getByRole("button", { name: "Edit Item Name for 0000000050, serial 1", exact: true }).click();
  await table.getByRole("combobox", { name: "Item names for 0000000050, serial 1", exact: true }).fill("PKO");
  await expect(page.getByRole("option", { name: "PKO", exact: true })).toBeInViewport();
  await expect(region.getByRole("option", { name: "PKO", exact: true })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Next page" }).click();
  const editor = table.getByRole("combobox", { name: "Item names for 0000000025, serial 20", exact: true });
  await table.getByRole("button", { name: "Edit Item Name for 0000000025, serial 20", exact: true }).click();
  await editor.fill("PKO");
  await expect(page.getByRole("option", { name: "PKO", exact: true })).toBeVisible();
  const scrollPosition = () => region.evaluate(({ scrollLeft, scrollTop }) => ({ scrollLeft, scrollTop }));
  await page.getByRole("option", { name: "PKO", exact: true }).click();
  const save = table.getByRole("button", { name: "Save Item Names" });
  await save.scrollIntoViewIfNeeded();
  const beforeSave = await scrollPosition();
  const started = Date.now();
  await save.click();
  await expect(table.getByRole("row").filter({ has: page.getByRole("button", { name: "Edit Item Name for 0000000025, serial 20", exact: true }) })).toContainText("PKO");
  const saveMs = Date.now() - started;
  expect(await scrollPosition()).toEqual(beforeSave);
  expect(beforeSave.scrollLeft).toBeGreaterThan(0);
  expect(beforeSave.scrollTop).toBeGreaterThan(0);
  await expect(region.getByRole("rowheader").first()).toContainText("0000000025");
  await expect(tabs.getByRole("tab", { name: "By import item" })).toHaveAttribute("aria-selected", "true");
  await expect(table.getByRole("button", { name: "Edit Item Name for 0000000025, serial 19", exact: true })).toBeEnabled();
  const cachedTable = await page.locator('[role="tabpanel"][aria-hidden="true"] table').elementHandle();
  expect(cachedTable).not.toBeNull();
  const switchMs = await tabs.getByRole("tab", { name: "By product (Item Name × SION)" }).evaluate((button) => new Promise<number>((resolve) => {
    const start = performance.now();
    const observer = new MutationObserver(() => {
      const rows = document.querySelector('[role="tabpanel"][data-state="active"] table tbody tr');
      if (button.getAttribute("aria-selected") === "true" && rows) {
        observer.disconnect();
        resolve(Math.round(performance.now() - start));
      }
    });
    observer.observe(document, { subtree: true, childList: true, attributes: true });
    button.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, button: 0 }));
  }));
  await expect(table.getByRole("rowheader").first()).toContainText("0000000050");
  expect(await table.evaluate((node, cached) => node === cached, cachedTable)).toBe(true);
  const updatedDownloadEvent = page.waitForEvent("download");
  await page.getByRole("button", { name: /Export/ }).click();
  const updatedDownload = await updatedDownloadEvent;
  const updatedWorkbook = new ExcelJS.Workbook();
  await updatedWorkbook.xlsx.readFile((await updatedDownload.path())!);
  const updatedSheet = updatedWorkbook.getWorksheet("Item Report")!;
  expect(updatedSheet.getCell("B2").value).toBe("0000000050");
  expect(updatedSheet.getCell("H521").value).toBe("PKO");
  await page.setViewportSize({ width: 1440, height: 900 });
  const desktopWidths = await table.locator("thead [data-frozen]").evaluateAll((cells) => (
    cells.map((cell) => Math.round(cell.getBoundingClientRect().width))
  ));
  expect(desktopWidths).toEqual([72, 160, 120, 135, 135]);
  expect(masterRequests).toBe(1);
  test.info().annotations.push({ type: "mocked browser latency", description: `Save to cell ${saveMs} ms; cached product switch to table commit ${switchMs} ms` });
  const renderTimings = await page.evaluate(() => Reflect.get(window, "itemReportRenderTimings"));
  test.info().annotations.push({ type: "mock response end to table commit (ms)", description: JSON.stringify(renderTimings) });
  expect(reportRequests).toHaveLength(2);
});

test("Product Mapping preserves the Licence Import Item page when confirming", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockShell(page, MANAGER);
  let listingRequests = 0;
  let confirmedKey: string | undefined;
  let savedBody: unknown;
  const records = Array.from({ length: 25 }, (_, i) => ({
    key: `pair-${i}`,
    description: `Original import description ${i + 1}`,
    hsn: "00123456", sions: ["E126"], items: [], mixed: false, version: 0,
    source_id: i + 1, source_revision: 1, licences: ["00001"], occurrences: 1, related: [], pending: true, reapproval: false,
  }));
  await page.route("**/api/item-pivot/matching/item-name-mapping/import/approvals/?*", (route) => {
    listingRequests++;
    const rows = records.filter((row) => row.key !== confirmedKey);
    return route.fulfill({ json: { rows, total: rows.length, can_apply: true, counts: { import: rows.length, boe: 2, allotment: 1 } } });
  });
  await page.route("**/api/masters/item-names/?*", (route) => route.fulfill({ json: { results: [{ id: 1, name: "PKO" }] } }));
  await page.route("**/api/item-pivot/matching/item-name-mapping/import/approvals/save/", (route) => {
    savedBody = route.request().postDataJSON();
    confirmedKey = records[4].key;
    return route.fulfill({ json: {
      approval: { version: 1, items: [{ id: 1, name: "PKO" }] }, applied: 2, conflicts: 0, overridden: 0,
      counts: { import: records.length - 1, boe: 2, allotment: 1 }, confirmed_keys: [confirmedKey],
    } });
  });
  await page.goto("/mapping");
  const table = page.getByRole("table", { name: "Product mappings" });
  await expect(page.getByRole("tab")).toHaveText(["Licence Import Item (25)", "BOE & Allotment (3)"]);
  await expect(table.getByRole("columnheader")).toHaveText(["ORIGINAL ITEM DESCRIPTION", "HSN", "SION", "SELECT ITEM NAME"]);
  const region = page.getByRole("region", { name: "Scrollable product mappings" });
  const mountedRegion = await region.elementHandle();
  const layout = await region.evaluate((node) => {
    node.scrollTop = 120;
    node.scrollLeft = node.scrollWidth;
    return {
      headerOffset: Math.abs(node.querySelector("th")!.getBoundingClientRect().top - node.getBoundingClientRect().top),
      documentFits: document.documentElement.scrollWidth <= innerWidth,
      horizontal: node.scrollLeft,
    };
  });
  expect(layout.headerOffset).toBeLessThanOrEqual(2);
  expect(layout.documentFits).toBe(true);
  expect(layout.horizontal).toBeGreaterThan(0);
  const row = table.getByRole("row").filter({ hasText: records[4].description });
  await row.getByRole("combobox").fill("PKO");
  await expect(page.getByRole("option", { name: "PKO" })).toBeInViewport();
  await page.getByRole("option", { name: "PKO" }).click();
  const confirm = row.getByRole("button", { name: "CONFIRM", exact: true });
  await confirm.scrollIntoViewIfNeeded();
  const scrollPosition = () => region.evaluate(({ scrollTop, scrollLeft }) => ({ scrollTop, scrollLeft }));
  const beforeConfirm = await scrollPosition();
  await confirm.click();
  await expect(page.getByText("Mapping confirmed. 2 import items updated.")).toBeVisible();
  await expect(row).toHaveCount(0);
  expect(savedBody).toEqual({ workspace: true, source_id: 5, source_revision: 1, description: records[4].description, hsn_code: "00123456", item_ids: [1], expected_version: 0 });
  expect(await scrollPosition()).toEqual(beforeConfirm);
  expect(await region.evaluate((node, mounted) => node === mounted, mountedRegion)).toBe(true);
  expect(listingRequests).toBe(1);
});

test("Item Pivot presents canonical names and a separate Unmapped Items section", async ({ page }) => {
  await mockShell(page);
  await page.route("**/api/item-pivot/available-norms/**", (route) =>
    route.fulfill({ json: [{ norm_class: "E1", description: "Confectionery" }] }));
  const item = {
    canonical_item_id: 17, item_name: "Refined Olive Oil", product_category: "OTHER INGREDIENTS",
    planning_priority: 2, sions: ["E1", "E5"], hsn_codes: ["15091000", "15099090"],
    license_count: 2, boe_used_cif: "100", allotted_cif: "120", planned_cif: "200",
  };
  const itemSummary = [item, { canonical_item_id: null, item_name: "Unapproved source", product_category: "FRUIT JUICE", license_count: 1 }];
  const group = {
    notification_number: "1", purchase_status: { id: 1, name: "Global Exim" }, license_count: 2,
    licenses: [], item_groups: [], totals: { items: {} }, item_summary: itemSummary,
  };
  await page.route("**/api/reports/item-pivot/**", (route) => route.fulfill({
    json: { groups: [group], grand_total: { license_count: 2, item_summary: itemSummary }, summary: {} },
  }));
  await page.goto("/reports/item-pivot");
  await page.getByRole("button", { name: /E1.*Confectionery/ }).click();

  for (const heading of ["TOTAL SUMMARY — ALL NOTIFICATIONS", "Item Summary — Notification 1 · Global Exim"]) {
    if (heading.startsWith("Item Summary")) await page.getByRole("button", { name: "Notification 1 · Global Exim (2)" }).click();
    const summary = page.locator('[data-slot="card"]').filter({ has: page.getByRole("heading", { name: heading }) });
    const itemRow = summary.getByRole("row").filter({ has: page.getByRole("cell", { name: "Refined Olive Oil", exact: true }) });
    await expect(itemRow.getByRole("cell", { name: "E1, E5" })).toBeVisible();
    await expect(itemRow.getByRole("cell", { name: "15091000, 15099090" })).toBeVisible();
    await expect(summary.getByRole("rowgroup", { name: "Unmapped Items" }).getByRole("cell", { name: "Unmapped Item", exact: true })).toBeVisible();
    await expect(summary.getByText(/OTHER INGREDIENTS|FRUIT JUICE|Unapproved source/)).toHaveCount(0);
  }
});
