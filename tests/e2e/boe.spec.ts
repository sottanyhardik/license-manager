import { test, expect, signIn, visit, firstId, TABLE } from "./fixtures";
import { BOE } from "./routes";

test.beforeEach(async ({ page }) => { await signIn(page); });
for (const p of BOE) test(`boe route ${p} loads without errors`, async ({ page }) => { await visit(page, p); });

test("bill of entries list renders a table or an empty state", async ({ page }) => {
  await visit(page, "/bill-of-entries");
  await expect(page.locator(`${TABLE}, article, [role=listitem]`).first().or(page.getByText(/no .* found|no data|nothing|empty/i).first())).toBeVisible();
});

test("bill of entries create control opens a form (dialog/drawer or create page)", async ({ page }) => {
  await visit(page, "/bill-of-entries");
  const url = page.url();
  await page.getByRole("button", { name: /^(\+\s*)?(new|create|add)\b/i }).or(page.getByRole("link", { name: /^(\+\s*)?(new|create|add)\b/i })).first().click();
  await expect.poll(async () => (await page.getByRole("dialog").count()) > 0 || page.url() !== url).toBe(true);
  if (await page.getByRole("dialog").count()) { await page.keyboard.press("Escape"); await expect(page.getByRole("dialog")).toBeHidden(); }
});

test("BOE transfer-letter page for the first BOE loads", async ({ page }) => {
  const id = await firstId(page, "bill-of-entries");
  test.skip(!id, "no BOEs in data");
  await visit(page, `/bill-of-entries/${id}/generate-transfer-letter`);
});
