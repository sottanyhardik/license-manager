import { test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import fs from "node:fs";
import path from "node:path";

// Visual QA capture: mocked API (no real data), writes PNGs + axe summary to docs/ui-ux/screenshots.
const OUT = path.resolve(process.cwd(), "../docs/ui-ux/screenshots");
const user = {
  id: 1, username: "visual.operator", first_name: "Visual", last_name: "Operator", is_superuser: true,
  roles: ["LICENSE_MANAGER", "ALLOTMENT_MANAGER", "BOE_MANAGER", "TRADE_MANAGER", "USER_MANAGER"],
};
const ROUTES = [
  "/planning", "/admin/users", "/admin/users/create", "/admin/activity-log", "/settings", "/ledger-upload", "/license-ledger", "/reconciliation", "/reconciliation-issues", "/trades/create", "/bill-of-entries/create", "/allotments/create", "/incentive-licenses", "/masters/hs-codes", "/reports/active-licenses", "/reports/item-pivot", "/reports/item-report", "/reports/parle/sion-e1", "/reports/planned-report", "/reports/license-purchase-profit", "/reports/download-license",
 "/login", "/dashboard", "/licenses", "/licenses/create", "/allotments", "/bill-of-entries", "/trades", "/reports/expiring-licenses", "/profile", "/nope"];
const VIEWPORTS = [{ n: "1440", w: 1440, h: 900 }, { n: "390", w: 390, h: 844 }];

async function setup(page: Page, theme: string) {
  await page.addInitScript(([u, t]) => {
    localStorage.setItem("access", "t"); localStorage.setItem("refresh", "t");
    localStorage.setItem("user", JSON.stringify(u)); localStorage.setItem("theme", t as string);
  }, [user, theme] as const);
  await page.route((u) => u.pathname.startsWith("/api/"), async (route) => {
    const p = new URL(route.request().url()).pathname;
    const body = p.endsWith("/auth/me/") ? user
      : /available-roles\/?$/.test(p) ? []
      : p.endsWith("/dashboard/") ? { license_stats: { total: 42, active: 36, expired: 2, null_dfia: 1, expiring_soon: 3 }, allotment_stats: { total: 18, recent: [] }, boe_stats: { total: 27, pending_invoices: 4, recent: [] }, expiring_licenses: [], boe_monthly_trend: [] }
      : { results: [], count: 0 };
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
  });
}

test("capture ledger screenshots", async ({ browser }) => {
  test.setTimeout(900_000);
  fs.mkdirSync(OUT, { recursive: true });
  const summary: Record<string, string[]> = {};
  const metrics: Record<string, unknown> = {};
  const blank: string[] = [];
  for (const theme of ["light", "dark"]) {
    for (const vp of VIEWPORTS) {
      if (theme === "dark" && vp.n === "390") continue;
      const ctx = await browser.newContext({ viewport: { width: vp.w, height: vp.h } });
      let page = await ctx.newPage();
      await setup(page, theme);
      for (const r of ROUTES) {
        const name = `${r.replace(/\W+/g, "_") || "root"}-${theme}-${vp.n}`;
        // A blank document (dev server reloading mid-run, failed navigation) would silently score "no violations"
        // and a blank PNG, so retry, and fail the run if a capture is still blank.
        let ok = false;
        for (let attempt = 0; attempt < 5 && !ok; attempt++) {
          if (attempt) {
            // The dev server dropped the connection and the tab is stuck on a chrome-error page: back off, then use a fresh tab.
            await page.waitForTimeout(2_000);
            if (page.url().startsWith("chrome-error:")) { await page.close(); page = await ctx.newPage(); await setup(page, theme); }
          }
          await page.goto(r, { waitUntil: "networkidle" }).catch(() => {});
          ok = await page.waitForFunction(() => document.body.innerText.trim().length > 0 && document.title.length > 0, undefined, { timeout: 10_000 }).then(() => true, () => false);
        }
        if (!ok) {
          const st = await page.evaluate(() => ({ title: document.title, text: document.body.innerText.trim().length, html: document.body.innerHTML.length })).catch(() => null);
          blank.push(`${name} [url=${page.url()} state=${JSON.stringify(st)}]`);
        }
        await page.waitForTimeout(400);
        await page.screenshot({ path: path.join(OUT, `${name}.png`), fullPage: false });
        const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
        metrics[name] = await page.evaluate(() => {
          const vis = (el: Element) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none"; };
          const nav = document.querySelector("nav.tb-nav, header.tb-nav") as HTMLElement | null;
          const h1 = document.querySelector("main h1, h1") as HTMLElement | null;
          const sizes: Record<string, number> = {};
          document.querySelectorAll("body *").forEach((el) => {
            if (!vis(el) || !Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent?.trim())) return;
            const fs = getComputedStyle(el).fontSize; sizes[fs] = (sizes[fs] || 0) + 1;
          });
          const h = h1?.getBoundingClientRect();
          return { navH: nav ? Math.round(nav.getBoundingClientRect().height) : null, h1: h ? { x: Math.round(h.x), y: Math.round(h.y), fs: getComputedStyle(h1!).fontSize } : null, sizes, overflowX: document.documentElement.scrollWidth > window.innerWidth };
        });
        summary[name] = res.violations.filter((v) => ["serious", "critical"].includes(v.impact ?? "")).map((v) => `${v.id}(${v.nodes.length})`);
      }
      await ctx.close();
    }
  }
  fs.writeFileSync(path.join(OUT, "axe-summary.json"), JSON.stringify(summary, null, 1));
  fs.writeFileSync(path.join(OUT, "metrics.json"), JSON.stringify(metrics, null, 1));
  if (blank.length) throw new Error(`Blank captures (results above are not trustworthy): ${blank.join(", ")}`);
});
