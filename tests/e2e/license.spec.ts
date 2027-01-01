import { test, expect, signIn, visit, firstId, TABLE } from "./fixtures";
import { LICENSE } from "./routes";

test.beforeEach(async ({ page }) => { await signIn(page); });
for (const p of LICENSE) test(`license route ${p} loads without errors`, async ({ page }) => { await visit(page, p); });

test("licenses list renders a table or an empty state", async ({ page }) => {
  await visit(page, "/licenses");
  await expect(page.locator(`${TABLE}, article, [role=listitem]`).first().or(page.getByText(/no .* found|no data|nothing|empty/i).first())).toBeVisible();
});

test("licenses create control opens a form (dialog/drawer or create page)", async ({ page }) => {
  await visit(page, "/licenses");
  const url = page.url();
  await page.getByRole("button", { name: /^(\+\s*)?(new|create|add)\b/i }).or(page.getByRole("link", { name: /^(\+\s*)?(new|create|add)\b/i })).first().click();
  await expect.poll(async () => (await page.getByRole("dialog").count()) > 0 || page.url() !== url).toBe(true);
  if (await page.getByRole("dialog").count()) { await page.keyboard.press("Escape"); await expect(page.getByRole("dialog")).toBeHidden(); }
});

test("license overview for the first license loads", async ({ page }) => {
  const id = await firstId(page, "licenses");
  test.skip(!id, "no licenses in data");
  await visit(page, `/licenses/${id}/overview`);
});
