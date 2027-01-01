import { expect, test } from "@playwright/test";
import { writeFileSync } from "node:fs";

/**
 * Real-scale UI timings for a production build. GET-only navigation. Needs PERF_ACCESS_TOKEN (a short-lived access token,
 * never printed or stored) and a backend behind the preview proxy. Writes docs/master-transformation/ui-perf-results.json.
 */
const TOKEN = process.env.PERF_ACCESS_TOKEN;
test.skip(!TOKEN, "PERF_ACCESS_TOKEN not set");

const ROUTES: Array<{ route: string; pick?: string }> = [
  { route: "/dashboard" }, { route: "/licenses" }, { route: "/allotments" }, { route: "/bill-of-entries" }, { route: "/trades" },
  { route: "/license-ledger" }, { route: "/masters/hs-codes" }, { route: "/admin/activity-log" },
  { route: "/reports/active-licenses" }, { route: "/reports/item-report" }, { route: "/reports/item-pivot", pick: "E1" },
];

const rows: unknown[] = [];
test.afterAll(() => { writeFileSync("../docs/master-transformation/ui-perf-results.json", JSON.stringify(rows, null, 1)); });

for (const { route, pick } of ROUTES) {
  test(`timings ${route}${pick ? ` (norm ${pick})` : ""}`, async ({ browser, request }) => {
    test.setTimeout(300_000);
    const me = await request.get("/api/auth/me/", { headers: { Authorization: `Bearer ${TOKEN}` } });
    expect(me.status(), "token rejected by /auth/me").toBe(200);
    const user = JSON.stringify(await me.json());
    const ctx = await browser.newContext({ baseURL: process.env.PERF_BASE_URL || "http://127.0.0.1:41900", viewport: { width: 1440, height: 900 } });
    await ctx.addInitScript(([a, u]) => { localStorage.setItem("access", a); localStorage.setItem("user", u); localStorage.setItem("theme", "light"); }, [TOKEN!, user]);
    const page = await ctx.newPage();
    const calls: Array<{ path: string; status: number; ms: number; kb: number }> = [];
    page.on("response", r => {
      if (!r.url().includes("/api/")) return;
      const u = new URL(r.url());
      calls.push({ path: u.pathname + (u.search ? "?..." : ""), status: r.status(), ms: Math.round(r.request().timing().responseEnd), kb: Math.round(Number(r.headers()["content-length"] ?? 0) / 1024) });
    });
    await page.addInitScript(() => {
      const w = window as unknown as Record<string, number>;
      w.__cls = 0; w.__lcp = 0; w.__tbt = 0;
      new PerformanceObserver(l => { for (const e of l.getEntries() as any[]) if (!e.hadRecentInput) w.__cls += e.value; }).observe({ type: "layout-shift", buffered: true });
      new PerformanceObserver(l => { const e = l.getEntries().at(-1) as any; if (e) w.__lcp = e.startTime; }).observe({ type: "largest-contentful-paint", buffered: true });
      new PerformanceObserver(l => { for (const e of l.getEntries()) w.__tbt += Math.max(0, e.duration - 50); }).observe({ type: "longtask", buffered: true });
    });
    const t0 = Date.now();
    let status = "ok", readyMs = -1;
    try {
      await page.goto(route, { waitUntil: "domcontentloaded", timeout: 120_000 });
      await page.locator("main").first().waitFor({ timeout: 60_000 });
      if (pick) await page.getByText(pick, { exact: true }).first().click({ timeout: 30_000 });
      await page.waitForLoadState("networkidle", { timeout: 200_000 });
      readyMs = Date.now() - t0;                       // "ready" = app shell rendered and no request in flight
    } catch (e) { status = "FAIL: " + String(e).split("\n")[0].slice(0, 100); }
    const m = await page.evaluate(() => {
      const nav = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming;
      const w = window as unknown as Record<string, number> & { performance: { memory?: { usedJSHeapSize: number } } };
      return { dcl: Math.round(nav?.domContentLoadedEventEnd ?? 0), load: Math.round(nav?.loadEventEnd ?? 0), lcp: Math.round(w.__lcp), cls: Math.round(w.__cls * 1000) / 1000, tbt: Math.round(w.__tbt),
        heapMB: Math.round((w.performance.memory?.usedJSHeapSize ?? 0) / 1048576), domNodes: document.getElementsByTagName("*").length, rowCount: document.querySelectorAll("table tbody tr, [role=row]").length,
        bodyChars: document.body.innerText.length };
    });
    const slow = [...calls].sort((a, b) => b.ms - a.ms)[0];
    const big = [...calls].sort((a, b) => b.kb - a.kb)[0];
    const row = { route: route + (pick ? ` [${pick}]` : ""), status, readyMs, ...m, apiCalls: calls.length, failed: calls.filter(c => c.status >= 400).map(c => `${c.status} ${c.path}`), slowest: slow && `${slow.path} ${slow.ms}ms`, largest: big && `${big.path} ${big.kb}KB` };
    rows.push(row);
    console.log("UIPERF", JSON.stringify(row));
    await ctx.close();
    await new Promise(r => setTimeout(r, 7000)); // stay under the per-user API burst limit
  });
}

// Cost of the heaviest payloads on the client: download, JSON parse, retained heap. Measured in the browser, GET only.
const PAYLOADS = [
  "/api/reports/item-report/?min_balance=200",
  "/api/reports/item-pivot/?format=json&days=30&min_balance=200&license_status=active",
  "/api/reports/active-licenses/",
  "/api/reports/planned-report/",
];
const payloadRows: unknown[] = [];
test.afterAll(() => { if (payloadRows.length) writeFileSync("../docs/master-transformation/ui-perf-payloads.json", JSON.stringify(payloadRows, null, 1)); });

for (const url of PAYLOADS) {
  test(`payload cost ${url.slice(0, 60)}`, async ({ browser, request }) => {
    test.setTimeout(300_000);
    const me = await request.get("/api/auth/me/", { headers: { Authorization: `Bearer ${TOKEN}` } });
    const user = JSON.stringify(await me.json());
    const ctx = await browser.newContext({ baseURL: process.env.PERF_BASE_URL || "http://127.0.0.1:41900" });
    await ctx.addInitScript(([a, u]) => { localStorage.setItem("access", a); localStorage.setItem("user", u); }, [TOKEN!, user]);
    const page = await ctx.newPage();
    await page.goto("/dashboard", { waitUntil: "networkidle" });
    const r = await page.evaluate(async ([u, tok]) => {
      const mem = () => (performance as unknown as { memory?: { usedJSHeapSize: number } }).memory?.usedJSHeapSize ?? 0;
      const h0 = mem();
      const t0 = performance.now();
      const res = await fetch(u, { headers: { Authorization: `Bearer ${tok}` } });
      const text = await res.text();
      const t1 = performance.now();
      const data = JSON.parse(text);
      const t2 = performance.now();
      const keys = Array.isArray(data) ? data.length : Object.keys(data).length;
      return { status: res.status, mb: Math.round((text.length / 1048576) * 10) / 10, downloadMs: Math.round(t1 - t0), parseMs: Math.round(t2 - t1), heapGrowthMB: Math.round((mem() - h0) / 1048576), topLevel: keys };
    }, [url, TOKEN!]);
    console.log("PAYLOAD", url.slice(0, 70), JSON.stringify(r));
    payloadRows.push({ url, ...r });
    await ctx.close();
    await new Promise(res => setTimeout(res, 5000));
  });
}
