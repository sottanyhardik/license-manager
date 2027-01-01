import { chromium, type FullConfig } from "@playwright/test";
import { writeFileSync } from "node:fs";

/** One UI login for the whole run (login is throttled to 10/min); specs replay the tokens via fixtures.signIn. Credentials come from env only. */
const need = (k: string) => {
  const v = process.env[k];
  if (!v) throw new Error(`${k} must be set to run the e2e suite`);
  return v;
};

export default async function globalSetup(config: FullConfig) {
  const browser = await chromium.launch();
  const page = await browser.newPage({ baseURL: config.projects[0].use.baseURL });
  await page.goto("/login", { waitUntil: "networkidle" });
  await page.locator("#login-username").fill(need("LM_USERNAME"));
  await page.locator("#login-password").fill(need("LM_PASSWORD"));
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/dashboard");
  const s = await page.evaluate(() => Object.fromEntries(["access", "refresh", "user"].map(k => [k, localStorage.getItem(k) ?? ""]).filter(([, v]) => v)));
  writeFileSync(`${__dirname}/.session.json`, JSON.stringify(s));
  await browser.close();
}
