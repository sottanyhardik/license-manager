import { test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { writeFileSync } from "node:fs";
import { signIn } from "./realApi";

/**
 * Accessibility sweep: axe (WCAG 2.0/2.1/2.2 A+AA) over every route, three configurations.
 * Opt-in; isolated seeded test DB only. It RECORDS findings (docs/master-transformation/a11y-results.json) and
 * only fails on a crash, so it can be used to measure, then ratcheted into a gate once the baseline is fixed.
 */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");

const ROUTES = [
  "/dashboard", "/licenses", "/licenses/create", "/licenses/2509/overview", "/planning", "/allotments", "/allotments/create", "/allotments/1/allocate",
  "/bill-of-entries", "/bill-of-entries/create", "/trades", "/trades/create", "/trades/2/edit", "/incentive-licenses", "/incentive-licenses/create",
  "/license-ledger", "/license-ledger/download-requests", "/ledger-upload", "/reconciliation", "/reconciliation-issues",
  "/reports", "/reports/active-licenses", "/reports/expiring-licenses", "/reports/item-pivot", "/reports/item-report", "/reports/license-purchase-profit",
  "/reports/planned-report", "/reports/parle/sion-e1", "/reports/parle/sion-e5", "/reports/parle/sion-e126", "/reports/parle/sion-e132",
  "/masters/companies", "/masters/hs-codes", "/masters/item-names", "/masters/sion-classes", "/admin/users", "/admin/users/create", "/admin/activity-log", "/profile",
];
const CONFIGS = [
  { name: "light-1440", width: 1440, height: 900, theme: "light" },
  { name: "light-390", width: 390, height: 844, theme: "light" },
  { name: "dark-1440", width: 1440, height: 900, theme: "dark" },
];

type Finding = { rule: string; impact: string; nodes: number; help: string; sample: string };
const results: Record<string, unknown> = {};

for (const cfg of CONFIGS) {
  test(`axe sweep ${cfg.name}`, async ({ browser }) => {
    test.setTimeout(1_500_000);
    const ctx = await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL, viewport: { width: cfg.width, height: cfg.height }, colorScheme: cfg.theme as "light" | "dark" });
    const page = await ctx.newPage();
    await page.addInitScript(t => { try { localStorage.setItem("theme", t); } catch { /* storage unavailable */ } }, cfg.theme);
    await signIn(page);
    const rows: Array<{ route: string; rendered?: boolean; finalPath: string; themeAttr: string; bodyLuminance: number; structure: Record<string, unknown>; findings: Finding[] }> = [];
    for (const route of ROUTES) {
      // A page only counts once the app shell has really rendered; a blank shell (e.g. auth/me throttled by the
      // 180/min API limit) would otherwise score as "clean". Pace the sweep, wait for <main>, retry once after a pause.
      const render = async () => {
        await page.goto(route, { waitUntil: "domcontentloaded" });
        await page.waitForLoadState("networkidle").catch(() => {});
        return page.locator('main, [role="main"]').first().waitFor({ timeout: 12_000 }).then(() => true).catch(() => false);
      };
      let rendered = await render();
      if (!rendered) { await page.waitForTimeout(25_000); rendered = await render(); }
      await page.waitForTimeout(800);
      const structure = await page.evaluate(() => ({
        title: document.title, lang: document.documentElement.lang, h1: document.querySelectorAll("h1").length,
        main: document.querySelectorAll("main, [role=main]").length, nav: document.querySelectorAll("nav, [role=navigation]").length,
        imgNoAlt: [...document.querySelectorAll("img")].filter(i => !i.hasAttribute("alt")).length,
      }));
      const themeAttr = await page.evaluate(() => document.documentElement.getAttribute("data-theme") ?? "");
      const bg = await page.evaluate(() => { const m = getComputedStyle(document.body).backgroundColor.match(/\d+(\.\d+)?/g)?.map(Number) ?? [255, 255, 255]; return Math.round(0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]); });
      let findings: Finding[] = [];
      try {
        const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
        findings = r.violations.map(v => ({ rule: v.id, impact: String(v.impact), nodes: v.nodes.length, help: v.help, sample: v.nodes[0]?.target.join(" ").slice(0, 120) ?? "" }));
      } catch (e) { findings = [{ rule: "AXE_ERROR", impact: "n/a", nodes: 0, help: String(e).slice(0, 120), sample: "" }]; }
      rows.push({ route, rendered, finalPath: new URL(page.url()).pathname, themeAttr, bodyLuminance: bg, structure, findings });
      await page.waitForTimeout(4_500); // pacing: ~8 req/page keeps well under the burst limit
      console.log("A11Y", cfg.name, route, rendered ? "" : "NOT-RENDERED", findings.map(f => `${f.rule}:${f.impact}x${f.nodes}`).join(",") || "clean");
    }
    results[cfg.name] = rows;
    writeFileSync(`../docs/master-transformation/a11y-results-${cfg.name}.json`, JSON.stringify(rows, null, 1));
    await ctx.close();
  });
}
