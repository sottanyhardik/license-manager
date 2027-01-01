import { test as base, expect, type Page } from "@playwright/test";
import { api } from "../../frontend/e2e/realApi";
import { readFileSync } from "node:fs";

export { expect, api };

/** Replays the session saved by global-setup (no per-test login, so no login throttling). */
export async function signIn(page: Page) {
  const s = JSON.parse(readFileSync(`${__dirname}/.session.json`, "utf8"));
  await page.addInitScript(e => { for (const [k, v] of Object.entries(e)) localStorage.setItem(k, v as string); }, s);
  await page.goto("/dashboard", { waitUntil: "networkidle" });
  await page.waitForURL("**/dashboard");
}

/** Auto fixture: records console errors, page errors and 5xx / failed requests; fails the test if any occurred. */
export const test = base.extend<{ monitor: { consoleErrors: string[]; badResponses: string[] } }>({
  monitor: [async ({ page }, use, testInfo) => {
    const m = { consoleErrors: [] as string[], badResponses: [] as string[] };
    page.on("console", msg => { if (msg.type() === "error" && !/status of 429/.test(msg.text())) m.consoleErrors.push(msg.text().slice(0, 200)); });
    page.on("pageerror", e => m.consoleErrors.push(`pageerror: ${e.message.slice(0, 200)}`));
    page.on("response", r => { if (r.status() >= 500) m.badResponses.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`); });
    page.on("requestfailed", r => { const f = r.failure()?.errorText ?? ""; if (!/ABORTED/.test(f)) m.badResponses.push(`FAILED ${r.method()} ${new URL(r.url()).pathname} ${f}`); });
    await use(m);
    await testInfo.attach("screenshot", { body: await page.screenshot({ fullPage: false }).catch(() => Buffer.from("")), contentType: "image/png" });
    expect.soft(m.consoleErrors, "console errors").toEqual([]);
    expect.soft(m.badResponses, "5xx / failed network").toEqual([]);
  }, { auto: true }],
});

/** Open a path and assert it rendered real content (not blank, not the crash boundary). */
export async function visit(page: Page, path: string) {
  await page.goto(path, { waitUntil: "networkidle" });
  await expect(page.locator("#root")).not.toBeEmpty();
  const text = (await page.locator("body").innerText()).trim();
  expect(text.length, `${path} rendered blank`).toBeGreaterThan(20);
  expect(text, `${path} hit the error boundary`).not.toMatch(/something went wrong|unexpected application error/i);
}

export async function firstId(page: Page, resource: string): Promise<string | null> {
  const r = await api(page, "GET", `${resource}/?page_size=1`);
  const j = r.json as { results?: { id: number }[] } | { id: number }[] | null;
  const row = Array.isArray(j) ? j[0] : j?.results?.[0];
  return row ? String(row.id) : null;
}

export const TABLE = "table, [role=table], [role=grid]";
