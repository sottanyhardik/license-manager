// Read-only page crawl as the demo superuser. Credentials come from backend/.demo_credentials.env (never printed).
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("../../frontend/node_modules/@playwright/test");
const env = Object.fromEntries(readFileSync(process.env.CRED_FILE || "backend/.demo_credentials.env", "utf8").trim().split("\n").map(l => l.split(/=(.*)/s).slice(0, 2)));
const BASE = process.env.BASE || "http://localhost:5173";
const allRoutes = ["/dashboard","/licenses","/licenses/create","/allotments","/allotments/create","/bill-of-entries","/bill-of-entries/create","/trades","/trades/create","/incentive-licenses","/incentive-licenses/create","/planning","/license-ledger","/license-ledger/download-requests","/ledger-upload","/reconciliation","/reconciliation-issues","/reports","/reports/active-licenses","/reports/expiring-licenses","/reports/item-pivot","/reports/item-report","/reports/license-purchase-profit","/reports/planned-report","/reports/download-license","/reports/parle/sion-e1","/reports/parle/sion-e5","/reports/parle/sion-e126","/reports/parle/sion-e132","/masters/companies","/masters/exchange-rates","/masters/groups","/masters/head-norms","/masters/hs-codes","/masters/item-names","/masters/ports","/masters/sion-classes","/admin/users","/admin/users/create","/admin/activity-log","/profile","/settings"];
const routes = process.env.ROUTES ? process.env.ROUTES.split(",") : allRoutes;
const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();
await page.goto(BASE + "/login", { waitUntil: "networkidle" });
await page.locator("#login-username").fill(env.DEMO_SUPERUSER);
await page.locator("#login-password").fill(env.DEMO_SUPERUSER_PASSWORD);
await page.getByRole("button", { name: "Sign in" }).click();
await page.waitForURL("**/dashboard", { timeout: 20000 });
const rows = [];
for (const r of routes) {
  const errs = [], bad = [];
  const onC = m => m.type() === "error" && errs.push(m.text().slice(0, 140));
  const onR = x => { const s = x.status(); if (s >= 400) bad.push(`${s} ${x.request().method()} ${new URL(x.url()).pathname}`); };
  page.on("console", onC); page.on("response", onR);
  let status = "ok", note = "";
  try { await page.goto(BASE + r, { waitUntil: "networkidle", timeout: 30000 }); await page.waitForTimeout(500); }
  catch (e) { status = "LOAD-FAIL"; note = e.message.slice(0, 80); }
  const info = await page.evaluate(() => ({ url: location.pathname, h1: document.querySelector("h1,h2")?.textContent?.trim().slice(0, 50) ?? "", overflow: document.documentElement.scrollWidth > innerWidth, boundary: /something went wrong|application error/i.test(document.body.innerText) }));
  page.off("console", onC); page.off("response", onR);
  await page.screenshot({ path: `${process.env.OUT_DIR || "docs/master-transformation/screenshots"}/${r.replace(/\//g, "_")}.png` });
  rows.push({ route: r, status, ...info, errs: [...new Set(errs)], bad: [...new Set(bad)], note });
  console.log(r, status, info.url !== r ? `-> ${info.url}` : "", `console:${errs.length} net:${bad.length}`, info.overflow ? "OVERFLOW" : "", info.boundary ? "ERRBOUNDARY" : "");
}
writeFileSync((process.env.OUT_JSON || "docs/master-transformation/crawl-results.json"), JSON.stringify(rows, null, 1));
await browser.close();
