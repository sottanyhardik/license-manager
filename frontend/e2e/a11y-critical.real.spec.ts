import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { signIn } from "./realApi";

/**
 * Release-blocking accessibility gate for the routes that failed the full sweep (a11y-sweep.real.spec.ts):
 * zero serious/critical axe violations (WCAG 2.0-2.2 A+AA). Opt-in; isolated seeded test DB only.
 * Prints the offending nodes so a failure is actionable.
 */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");

const ROUTES = [
  "/licenses", "/licenses/create", "/allotments", "/allotments/1/allocate", "/bill-of-entries", "/trades", "/trades/create", "/trades/2/edit",
  "/incentive-licenses", "/reconciliation", "/reconciliation-issues", "/admin/users", "/admin/users/create", "/admin/activity-log", "/masters/companies", "/masters/item-names", "/masters/sion-classes",
  "/planning", "/reports", "/reports/license-purchase-profit", "/licenses/1/overview",
];

for (const width of [1440, 390]) {
  test(`no serious or critical axe violations at ${width}px`, async ({ browser }) => {
    test.setTimeout(600_000);
    const ctx = await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL, viewport: { width, height: 900 } });
    const page = await ctx.newPage();
    await signIn(page);
    const failures: string[] = [];
    for (const route of ROUTES) {
      await page.goto(route, { waitUntil: "domcontentloaded" });
      await page.waitForLoadState("networkidle").catch(() => {});
      await expect(page.locator('main, [role="main"]').first(), `${route} did not render`).toBeVisible({ timeout: 30_000 });
      await page.waitForTimeout(800);
      // DEF-027 structure: specific title, exactly one <main>, exactly one <h1>.
      const st = await page.evaluate(() => ({
        title: document.title,
        main: document.querySelectorAll("main, [role=main]").length,
        h1: document.querySelectorAll("h1").length,
      }));
      if (st.title === "License Manager") failures.push(`${route} generic page title`);
      if (st.main !== 1) failures.push(`${route} has ${st.main} <main> landmarks`);
      if (st.h1 !== 1) failures.push(`${route} has ${st.h1} <h1>`);
      const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
      for (const v of r.violations.filter(x => x.impact === "serious" || x.impact === "critical")) {
        failures.push(`${route} ${v.id} (${v.impact}) x${v.nodes.length}: ${v.nodes.slice(0, 3).map(n => n.html.replace(/\s+/g, " ").slice(0, 150)).join(" || ")}`);
      }
      await page.waitForTimeout(3500);
    }
    console.log("A11YCRIT", width, failures.length ? "\n" + failures.join("\n") : "none");
    expect(failures, failures.join("\n")).toEqual([]);
    await ctx.close();
  });
}
