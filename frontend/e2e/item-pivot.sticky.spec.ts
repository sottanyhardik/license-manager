import { expect, test } from "@playwright/test";

const user = {
  id: 1,
  username: "pivot.layout",
  first_name: "Pivot",
  last_name: "Layout",
  is_superuser: true,
  roles: ["REPORT_VIEWER", "LICENSE_MANAGER"],
};

const reportPayload = {
  groups: [{
    notification_number: "2509",
    purchase_status: { id: 77, name: "Managed browser gate" },
    license_count: 1,
    issue_license_count: 0,
    totals: {
      total_cif: 1000,
      debited_cif: 100,
      allotted_cif: 50,
      planned_cif: 250,
      balance_cif: 600,
      items: {
        "PKO:E2E2509": {
          total_qty: 1000,
          allotted_qty: 50,
          allotted_cif: 50,
          debited_qty: 100,
          boe_used_cif: 100,
          billed_qty: 0,
          billed_cif: 0,
          balance_qty: 850,
          unit_price: 1,
          plan_qty: 250,
          planned_cif: 250,
        },
      },
    },
    item_groups: [{
      key: "PKO:E2E2509",
      item_name: "Palm Kernel Oil",
      product_category: "Oils",
      norm_class: "E2E2509",
      fields: [
        "description", "hsn_code", "total_qty", "debited_qty", "boe_used_cif", "allotted_qty", "allotted_cif",
        "billed_qty", "billed_cif", "balance_qty", "unit_price", "plan_qty", "planned_cif",
      ],
    }],
    licenses: Array.from({ length: 14 }, (_, index) => ({
      license_id: 250900 + index,
      license_number: `DFIA-E2E-${String(index + 1).padStart(2, "0")}`,
      expiry_date: "31-12-2026",
      exporter: "Managed Browser Foods Pvt Ltd",
      total_cif: 1000,
      debited_cif: 100,
      allotted_cif: 50,
      planned_cif: 250,
      balance_cif: 600,
      issue_count: 0,
      items: {
        "PKO:E2E2509": {
          description: "Palm kernel oil fractions for managed browser sticky layout verification",
          hsn_code: "15132910",
          total_qty: 1000 + index,
          debited_qty: 100,
          boe_used_cif: 100,
          allotted_qty: 50,
          allotted_cif: 50,
          billed_qty: 0,
          billed_cif: 0,
          balance_qty: 850,
          unit_price: 1,
          plan_qty: 250,
          planned_cif: 250,
        },
      },
    })),
  }],
  grand_total: { license_count: 1, item_summary: [] },
  summary: {},
};

async function mockShellAndOpenPivot(page: import("@playwright/test").Page) {
  await page.addInitScript((u) => {
    localStorage.setItem("access", "pivot-layout-token");
    localStorage.setItem("refresh", "pivot-layout-refresh");
    localStorage.setItem("user", JSON.stringify(u));
  }, user);
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.endsWith("/auth/me/")) return route.fulfill({ json: user });
    if (pathname.endsWith("/item-pivot/available-norms/")) {
      return route.fulfill({ json: [{ norm_class: "E2E2509", description: "Managed browser gate" }] });
    }
    if (pathname.endsWith("/masters/purchase-statuses/")) return route.fulfill({ json: { results: [] } });
    if (pathname.endsWith("/reports/item-pivot/")) return route.fulfill({ json: reportPayload });
    return route.fulfill({ json: { results: [], count: 0 } });
  });
  await page.goto("/reports/item-pivot", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /E2E2509 Managed browser gate/ }).click();
  await page.getByRole("button", { name: /^Notification 2509 · / }).click();
  await page.waitForLoadState("networkidle");
  await expect(page.locator("[data-item-pivot-sticky-stack]")).toBeVisible({ timeout: 15000 });
}

test("Item Pivot keeps its measured sticky stack aligned while scrolling and horizontally scrolling", async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error" && !message.text().includes("favicon")) errors.push(message.text()); });
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockShellAndOpenPivot(page);
  const stack = page.locator("[data-item-pivot-sticky-stack]");
  const banner = stack.locator("[data-item-pivot-notification]");
  const headers = stack.locator("[data-item-pivot-header-tier] th");
  const scroller = stack.locator("[data-item-pivot-scroll-container]");

  for (const [name, y] of [["top", 0], ["middle", 900], ["bottom", 1300]] as const) {
    await page.evaluate(scrollY => window.scrollTo(0, scrollY), y);
    await expect(banner).toBeVisible();
    const geometry = await page.evaluate(() => {
      const rect = (e: Element) => e.getBoundingClientRect();
      const nav = document.querySelector(".top-nav")!;
      const stack = document.querySelector("[data-item-pivot-sticky-stack]")!;
      const banner = stack.querySelector("[data-item-pivot-notification]")!;
      const rows = Array.from(stack.querySelectorAll("[data-item-pivot-header-tier]"));
      const first = rows[0].querySelector("th")!;
      // The first tier's own height comes from a cell that spans only that row
      // (the rowSpan=2 frozen cells cover both tiers).  The two tiers can differ
      // in height, so tier 2 must start where tier 1 ends — not one tier-2
      // height below tier 1's top.
      const firstTier = rows[0].querySelector("th:not([rowspan])") ?? first;
      const second = rows[1].querySelector("th:not([rowspan])")!;
      const visibleBody = Array.from(stack.querySelectorAll("tbody tr td")).find(cell => rect(cell).top >= rect(second).bottom - 1)!;
      return { nav: rect(nav), banner: rect(banner), first: rect(first), firstTier: rect(firstTier), second: rect(second), body: rect(visibleBody), backgrounds: [getComputedStyle(first).backgroundColor, getComputedStyle(second).backgroundColor] };
    });
    if (y > 0) {
      expect(Math.abs(geometry.banner.top - geometry.nav.bottom)).toBeLessThanOrEqual(2);
      expect(Math.abs(geometry.first.top - geometry.banner.bottom)).toBeLessThanOrEqual(2);
      expect(Math.abs(geometry.firstTier.top - geometry.first.top)).toBeLessThanOrEqual(2);
      expect(Math.abs(geometry.second.top - geometry.firstTier.bottom)).toBeLessThanOrEqual(2);
      expect(geometry.body.top).toBeGreaterThanOrEqual(geometry.second.bottom - 1);
    }
    expect(geometry.backgrounds.every(background => background !== "rgba(0, 0, 0, 0)")).toBeTruthy();
    await page.screenshot({ path: testInfo.outputPath(`item-pivot-${name}.png`) });
  }
  await scroller.evaluate(element => { element.scrollLeft = 500; element.dispatchEvent(new Event("scroll")); });
  expect(await scroller.evaluate(element => element.scrollLeft)).toBeGreaterThan(0);
  await expect(headers.first()).toBeVisible();
  expect(errors).toEqual([]);
});
