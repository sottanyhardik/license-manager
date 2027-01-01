import { test, expect, signIn, visit, firstId, TABLE } from "./fixtures";
import { ALLOTMENT } from "./routes";

test.beforeEach(async ({ page }) => { await signIn(page); });
for (const p of ALLOTMENT) test(`allotment route ${p} loads without errors`, async ({ page }) => { await visit(page, p); });

test("allotments list renders a table or an empty state", async ({ page }) => {
  await visit(page, "/allotments");
  await expect(page.locator(`${TABLE}, article, [role=listitem]`).first().or(page.getByText(/no .* found|no data|nothing|empty/i).first())).toBeVisible();
});

test("allotments create control opens a form (dialog/drawer or create page)", async ({ page }) => {
  await visit(page, "/allotments");
  const url = page.url();
  await page.getByRole("button", { name: /^(\+\s*)?(new|create|add)\b/i }).or(page.getByRole("link", { name: /^(\+\s*)?(new|create|add)\b/i })).first().click();
  await expect.poll(async () => (await page.getByRole("dialog").count()) > 0 || page.url() !== url).toBe(true);
  if (await page.getByRole("dialog").count()) { await page.keyboard.press("Escape"); await expect(page.getByRole("dialog")).toBeHidden(); }
});

test("allocate page for the first allotment loads", async ({ page }) => {
  const id = await firstId(page, "allotments");
  test.skip(!id, "no allotments in data");
  await visit(page, `/allotments/${id}/allocate`);
});
