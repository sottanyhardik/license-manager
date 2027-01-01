import { test, expect, signIn, visit } from "./fixtures";
import { PUBLIC, AUTH } from "./routes";

test.describe("auth (anonymous)", () => {
  for (const p of PUBLIC) test(`public route ${p} loads`, async ({ page }) => { await visit(page, p); });

  test("invalid login shows an error and stays on /login", async ({ page, monitor }, ti) => {
    test.skip(ti.project.name !== "desktop", "login POSTs are throttled; one project is enough");
    await page.goto("/login", { waitUntil: "networkidle" });
    await page.locator("#login-username").fill("no_such_user_e2e");
    await page.locator("#login-password").fill("definitely-wrong-password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText(/invalid|incorrect|no active account|unable|failed|credentials/i).first()).toBeVisible();
    await expect(page).toHaveURL(/\/login/);
    monitor.consoleErrors.length = 0; // the expected 401 logs a "Failed to load resource" console line
  });

  test("protected route redirects anonymous users to login", async ({ page }) => {
    await page.goto("/licenses", { waitUntil: "networkidle" });
    await expect(page).toHaveURL(/\/(login|401)/);
  });
});

test.describe("auth (signed in)", () => {
  test.beforeEach(async ({ page }) => { await signIn(page); });
  for (const p of AUTH) test(`${p} loads`, async ({ page }) => { await visit(page, p); });
});
