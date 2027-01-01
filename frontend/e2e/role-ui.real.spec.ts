import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, signIn } from "./realApi";

/** Role-based UI access through a real browser. Opt-in; isolated seeded test DB only (users are created there). One spec file per harness run. */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");
test.describe.configure({ mode: "default" });

type Profile = { name: string; roles: string[] };
const PROFILES: Profile[] = [
  { name: "lic_viewer", roles: ["LICENSE_VIEWER"] },
  { name: "trade_mgr", roles: ["TRADE_MANAGER"] },
  { name: "boe_mgr", roles: ["BOE_MANAGER"] },
  { name: "user_mgr", roles: ["USER_MANAGER"] },
  { name: "no_roles", roles: [] },
];

// route -> profiles that may open it (literal expectations from the role lists in authorizationRoles.ts / AppRoutes.tsx).
const ALLOWED: Record<string, string[]> = {
  "/dashboard": ["lic_viewer", "trade_mgr", "boe_mgr", "user_mgr", "no_roles"],
  "/profile": ["lic_viewer", "trade_mgr", "boe_mgr", "user_mgr", "no_roles"],
  "/licenses": ["lic_viewer"],
  "/licenses/create": [],
  "/licenses/2509/overview": ["lic_viewer", "trade_mgr"],
  "/planning": [],
  "/allotments": [],
  "/trades": ["trade_mgr"],
  "/trades/create": ["trade_mgr"],
  "/bill-of-entries": ["boe_mgr"],
  "/bill-of-entries/create": ["boe_mgr"],
  "/incentive-licenses": [],
  "/reports": ["trade_mgr", "boe_mgr"],
  "/reports/item-pivot": ["trade_mgr", "boe_mgr"],
  "/license-ledger": ["trade_mgr"],
  "/ledger-upload": [],
  "/reconciliation": ["trade_mgr", "boe_mgr"],
  "/reconciliation-issues": ["trade_mgr", "boe_mgr"],
  "/admin/users": ["user_mgr"],
  "/admin/activity-log": ["user_mgr"],
  "/masters/companies": ["lic_viewer", "trade_mgr", "boe_mgr", "user_mgr", "no_roles"], // route is unguarded by design (any signed-in user); the API enforces roles on the data
  "/settings": [],
};
// anchors that must NOT be offered in the DOM when the route is forbidden (navigation must never lead to /403)
const NAV_GUARDS: Record<string, string> = { "/trades": "trade_mgr", "/bill-of-entries": "boe_mgr", "/admin/users": "user_mgr", "/allotments": "", "/incentive-licenses": "" };

async function loginAs(browser: Browser, p: Profile): Promise<Page> {
  // Provision per test (not in a shared setup) so a worker restart after a failure cannot lose the credentials.
  const admin = await (await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL })).newPage();
  await signIn(admin);
  const password = `Rl#${crypto.randomUUID()}`; // random per run, never logged
  const body = { username: `e2e_${p.name}`, email: `e2e_${p.name}@example.invalid`, password, roles: p.roles, is_active: true };
  let r = await api(admin, "POST", "auth/users/", body);
  if (r.status >= 400) { // already created by an earlier test: reset password and roles
    const id = ((await api(admin, "GET", `auth/users/?search=e2e_${p.name}`)).json as any).results.find((u: any) => u.username === `e2e_${p.name}`).id;
    await api(admin, "PATCH", `auth/users/${id}/`, { roles: p.roles });
    r = await api(admin, "POST", `auth/users/${id}/reset-password/`, { password });
  }
  expect(r.status, r.text).toBeLessThan(300);
  await admin.context().close();
  const page = await (await browser.newContext({ baseURL: process.env.PLAYWRIGHT_BASE_URL })).newPage();
  await page.goto("/login", { waitUntil: "networkidle" });
  await page.locator("#login-username").fill(`e2e_${p.name}`);
  await page.locator("#login-password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/dashboard");
  await page.waitForLoadState("networkidle");
  return page;
}

for (const p of PROFILES) {
  test(`UI route access for ${p.name} (${p.roles.join("+") || "no roles"})`, async ({ browser }) => {
    test.setTimeout(120_000); // ~22 route loads plus user provisioning
    const page = await loginAs(browser, p);
    const wrong: string[] = [];
    for (const [route, allowed] of Object.entries(ALLOWED)) {
      await page.goto(route, { waitUntil: "domcontentloaded" });
      await page.waitForLoadState("networkidle").catch(() => {});
      const path = new URL(page.url()).pathname;
      const denied = path === "/403" || path === "/401" || path === "/login";
      const shouldAllow = allowed.includes(p.name);
      if (denied === shouldAllow) wrong.push(`${route}: ${denied ? `redirected to ${path}` : "opened"}, expected ${shouldAllow ? "allowed" : "denied"}`);
    }
    expect(wrong, wrong.join("\n")).toEqual([]);
    await page.context().close();
  });

  test(`navigation offers no link the role cannot open: ${p.name}`, async ({ browser }) => {
    const page = await loginAs(browser, p);
    await page.goto("/dashboard", { waitUntil: "networkidle" });
    const collect = () => page.evaluate(() => [...document.querySelectorAll("a[href]")].map(a => new URL((a as HTMLAnchorElement).href).pathname));
    const hrefs = await collect();
    // Navigation lives in menus that are not in the DOM until opened: open each trigger and collect again.
    const triggers = page.locator('header button[aria-haspopup], nav button[aria-haspopup], header button[aria-expanded], nav button[aria-expanded]');
    const n = await triggers.count();
    for (let i = 0; i < n; i++) {
      await triggers.nth(i).click({ timeout: 2000 }).catch(() => {});
      hrefs.push(...(await collect()));
      await page.keyboard.press("Escape");
    }
    console.log("NAV triggers opened:", n);
    const offered = [...new Set(hrefs)].filter(h => h in ALLOWED && !ALLOWED[h].includes(p.name));
    console.log("NAV", p.name, "offers", [...new Set(hrefs)].filter(h => h in ALLOWED).join(" "));
    expect(offered, `links to forbidden routes: ${offered.join(", ")}`).toEqual([]);
    await page.context().close();
  });
}

test("no-role user: company master data is denied by the API behind the open masters page", async ({ browser }) => {
  const page = await loginAs(browser, PROFILES[4]);
  const r = await api(page, "GET", "masters/companies/");
  expect(r.status, r.text).toBe(403);
  await page.context().close();
});

test("viewer sees no create/edit entry points on the licence list", async ({ browser }) => {
  const page = await loginAs(browser, PROFILES[0]);
  await page.goto("/licenses", { waitUntil: "networkidle" });
  const hrefs = await page.evaluate(() => [...document.querySelectorAll("a[href]")].map(a => new URL((a as HTMLAnchorElement).href).pathname));
  expect(hrefs.filter(h => h === "/licenses/create" || /^\/licenses\/\d+\/edit$/.test(h))).toEqual([]);
  await page.context().close();
});

for (const name of ["boe_mgr", "trade_mgr", "lic_viewer"]) {
  test(`licence overview page makes no forbidden API calls for ${name}`, async ({ browser }) => {
    const page = await loginAs(browser, PROFILES.find(x => x.name === name)!);
    const denied: string[] = [];
    page.on("response", r => { if (r.status() === 403 || r.status() === 401) denied.push(`${r.status()} ${new URL(r.url()).pathname}`); });
    await page.goto("/licenses/2509/overview", { waitUntil: "networkidle" });
    console.log("OVERVIEW", name, new URL(page.url()).pathname, [...new Set(denied)].join(" | ") || "no denied calls");
    expect([...new Set(denied)], "page opened but its API calls are forbidden").toEqual([]);
    await page.context().close();
  });
}
