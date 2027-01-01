import { test, expect, signIn, visit } from "./fixtures";

const KEY = ["/dashboard", "/licenses", "/bill-of-entries", "/allotments", "/trades", "/planning", "/reports"];

test.beforeEach(async ({ page }) => { await signIn(page); });
for (const p of KEY) test(`${p} has no page-level horizontal overflow`, async ({ page }) => {
  await visit(page, p);
  const { sw, cw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
  expect(sw, `scrollWidth ${sw} > viewport ${cw}`).toBeLessThanOrEqual(cw + 1);
});
