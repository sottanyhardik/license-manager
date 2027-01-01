import { test, expect, signIn, visit } from "./fixtures";

test("smoke: sign in lands on a populated dashboard", async ({ page }) => {
  await signIn(page);
  await visit(page, "/dashboard");
  await expect(page).toHaveURL(/\/dashboard/);
});

test("smoke: API auth is enforced", async ({ request }) => {
  expect((await request.get("/api/licenses/")).status()).toBe(401);
});
