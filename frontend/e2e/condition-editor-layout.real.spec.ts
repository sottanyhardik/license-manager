import { expect, test, type Locator, type Page } from "@playwright/test";
import { signIn } from "./realApi";

/** REAL BACKEND, disposable seeded DB only (scripts/test/run_data_bearing_browser_e2e.sh). Layout smoke test of the shared ConditionTreeEditor. */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");

const SHOTS = "../docs/sion-unification/e2e";
const issues: string[] = [];
test.beforeEach(async ({ page }) => {
  page.on("pageerror", e => issues.push(`pageerror ${e.message}`));
  await signIn(page);
});
test.afterEach(() => { expect(issues.splice(0), "page errors").toEqual([]); });

/** Nothing inside the editor may stick out past the editor's own box, or past the viewport. */
async function expectContained(page: Page, editor: Locator) {
  const vw = page.viewportSize()!.width;
  const bad = await editor.evaluate((el, viewport) => {
    const box = el.getBoundingClientRect();
    return [...el.querySelectorAll<HTMLElement>("*")].filter(n => {
      const r = n.getBoundingClientRect();
      return r.width > 0 && (r.right > Math.max(box.right, 0) + 1 || r.right > viewport + 1);
    }).map(n => `${n.tagName}[${n.getAttribute("aria-label") ?? ""}]`).slice(0, 5);
  }, vw);
  expect(bad, "elements overflowing the editor/viewport").toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "page horizontal overflow").toBeLessThanOrEqual(0);
}

for (const [name, width, height] of [["desktop", 1440, 900], ["mobile", 390, 844]] as const) {
  test(`pivot rule editor layout (${name})`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/reports/item-pivot/rules", { waitUntil: "networkidle" });
    await page.getByRole("button", { name: "New rule" }).click();
    const group = page.getByLabel("Group logic").first();
    await expect(group).toBeVisible();
    await page.getByRole("button", { name: "Group", exact: true }).first().click();
    await page.getByRole("button", { name: "Condition", exact: true }).first().click();
    await expect(page.getByLabel("Condition type")).toHaveCount(3);
    const editor = group.locator("xpath=ancestor::*[.//select[@aria-label='Condition type']][1]");
    await expectContained(page, editor);
    await page.screenshot({ path: `${SHOTS}/cond-pivot-${name}.png` });
  });

  test(`planning rule editor layout (${name})`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/sion/planning", { waitUntil: "networkidle" });
    await page.getByRole("tab", { name: /E2E2509/ }).click();
    await page.getByRole("button", { name: "New Rule" }).click();
    const editor = page.getByRole("region", { name: "Match rules" });
    await expect(editor).toBeVisible();
    await editor.getByRole("button", { name: "Group", exact: true }).first().click();
    await editor.getByRole("button", { name: "Condition", exact: true }).first().click();
    await expectContained(page, editor);
    await page.screenshot({ path: `${SHOTS}/cond-planning-${name}.png` });
  });
}
