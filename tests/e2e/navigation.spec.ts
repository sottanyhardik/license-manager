import { test, expect, signIn, visit } from "./fixtures";
import { REMAINING, NOT_FOUND } from "./routes";

test.beforeEach(async ({ page }) => { await signIn(page); });
for (const p of REMAINING) test(`route ${p} loads without errors`, async ({ page }) => { await visit(page, p); });

test("unknown route renders the 404 page", async ({ page }) => {
  await visit(page, NOT_FOUND);
  await expect(page.getByText(/404|not found/i).first()).toBeVisible();
});

test("sidebar/nav links navigate between modules", async ({ page }) => {
  await visit(page, "/dashboard");
  const burger = page.getByRole("button", { name: "Open navigation menu" });
  const mobile = await burger.isVisible(); // off-canvas drawer on tablet/mobile
  if (mobile) await burger.click();
  const nav = mobile ? page.locator("#mobile-navigation-drawer") : page.getByRole("navigation", { name: "Sidebar" });
  const link = nav.getByRole("link", { name: "Allotments" });
  if (!(await link.isVisible())) await nav.getByRole("button", { name: "Licenses" }).click(); // groups start collapsed off their own section
  await link.click();
  await expect(page).toHaveURL(/\/allotments/);
});

test("command palette (Search) opens and closes", async ({ page }) => {
  await visit(page, "/dashboard");
  await page.getByRole("button", { name: /^Search/ }).first().click();
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dlg).toBeHidden();
});
