import { type Page } from "@playwright/test";

/** Shared helpers for the opt-in real-backend money-flow specs (isolated seeded test DB only). */
// Login is throttled to 10/min (correct for production), so sign in through the UI once per worker and reuse the session.
let session: Record<string, string> | null = null;
export async function signIn(page: Page) {
  if (session) {
    await page.addInitScript(entries => { for (const [k, v] of Object.entries(entries)) localStorage.setItem(k, v as string); }, session);
    await page.goto("/dashboard", { waitUntil: "networkidle" });
    await page.waitForURL("**/dashboard");
    await page.waitForLoadState("networkidle"); // let post-login redirects/refreshes finish before evaluate() calls
    return;
  }
  await page.goto("/login", { waitUntil: "networkidle" });
  await page.locator("#login-username").fill(process.env.LM_USERNAME || "hardik");
  await page.locator("#login-password").fill(process.env.LM_PASSWORD || "admin@123");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/dashboard");
  session = await page.evaluate(() => Object.fromEntries(["access", "refresh", "user"].map(k => [k, localStorage.getItem(k) ?? ""]).filter(([, v]) => v)));
}

export const rawApi = (page: Page, method: string, path: string, body?: unknown) =>
  page.evaluate(async ([m, p, b]) => {
    const access = localStorage.getItem("access");
    const r = await fetch(`/api/${p}`, { method: m as string, headers: { "Content-Type": "application/json", Authorization: `Bearer ${access}` }, body: b ? JSON.stringify(b) : undefined });
    const text = await r.text();
    let json: unknown = null; try { json = JSON.parse(text); } catch { /* not json */ }
    return { status: r.status, json, text: text.slice(0, 300) };
  }, [method, path, body] as const);


// Back off on the API rate limit like a real client would (never retried for the race POSTs, which use rawApi).
export async function api(page: Page, method: string, path: string, body?: unknown) {
  for (let i = 0; ; i++) {
    let r;
    try { r = await rawApi(page, method, path, body); }
    catch (e) { if (method === "POST" || i >= 2 || !/context was destroyed/.test(String(e))) throw e; await page.waitForLoadState("networkidle"); continue; } // safe to retry reads/deletes only
    if (r.status !== 429 || i >= 4) return r;
    await page.waitForTimeout((Number(/(\d+) seconds/.exec(r.text)?.[1]) || 5) * 1000 + 500);
  }
}
export const num = (v: unknown) => Number(v);
export const cents = (v: number) => Math.round(v * 100);

