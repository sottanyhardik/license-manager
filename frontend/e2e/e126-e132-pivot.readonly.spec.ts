import { expect, test, type Page } from "@playwright/test";

/**
 * READ-ONLY Item Pivot checks for the E126 (PKO / Olive Oil and other) and E132 (PKO / Cheese and rest)
 * oil splits against the development database.  It only views and opens dialogs: it never creates,
 * edits or plans anything.  Opt in with LM_READONLY_E2E=1 and PLAYWRIGHT_BASE_URL=<running app>.
 */
const enabled = process.env.LM_READONLY_E2E === "1";

async function signIn(page: Page) {
  await page.goto("/login", { waitUntil: "networkidle" });
  await page.locator("#login-username").fill(process.env.LM_USERNAME || "hardik");
  await page.locator("#login-password").fill(process.env.LM_PASSWORD || "admin@123");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/dashboard");
}

async function openPivot(page: Page, licence: string, normCard: RegExp) {
  await page.goto("/reports/item-pivot", { waitUntil: "networkidle" });
  const filter = page.locator("#pivot-license-numbers");
  await filter.fill(licence);
  await filter.press("Enter");
  await page.getByText(normCard).first().click();
  await page.getByText(/^Notification \d/).first().click();
  await page.locator("th", { hasText: "PALM KERNEL OIL" }).first().waitFor({ timeout: 30_000 });
}

const headerOrder = async (page: Page) => (await page.locator("thead tr").first().allInnerTexts()).join(" ");

test.describe("E126 / E132 oil split pivot (read-only)", () => {
  test.skip(!enabled, "Opt-in: LM_READONLY_E2E=1 against a running development app.");

  test("E126: one PALM KERNEL OIL column, ordered before OLIVE OIL; debits drill down to the BOEs", async ({ page }, testInfo) => {
    await signIn(page);
    await openPivot(page, "3411008592", /Vegitable Pickles/);
    const heads = await headerOrder(page);
    expect(heads).not.toMatch(/\bPKO\b/);
    expect(heads.match(/PALM KERNEL OIL/g)).toHaveLength(1);
    expect(heads.indexOf("FOOD FLAVOUR")).toBeLessThan(heads.indexOf("PALM KERNEL OIL"));
    expect(heads.indexOf("PALM KERNEL OIL")).toBeLessThan(heads.indexOf("OLIVE OIL"));
    expect(await page.locator("th", { hasText: "REALLOCATED" }).count()).toBe(0);

    // The PKO debited quantity is clickable and the dialog total equals the cell value.
    const button = page.getByRole("button", { name: "BOE debits for PALM KERNEL OIL" }).first();
    const cellQty = Number((await button.innerText()).replace(/,/g, ""));
    expect(cellQty).toBeGreaterThan(0);
    await button.click();
    const table = page.getByRole("table", { name: "BOE debit records" });
    await expect(table).toBeVisible();
    const footer = (await table.locator("tfoot").innerText()).replace(/,/g, "");
    expect(footer).toContain(cellQty.toFixed(3));
    await expect(table.getByText("(by BOE item text)").first()).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("e126-pko-drilldown.png") });
  });

  test("E132: one PALM KERNEL OIL column next to CHEESE with a status badge", async ({ page }, testInfo) => {
    await signIn(page);
    await openPivot(page, "3411008159", /Namkeens/);
    const heads = await headerOrder(page);
    expect(heads).not.toMatch(/\bPKO\b/);
    expect(heads.match(/PALM KERNEL OIL/g)).toHaveLength(1);
    expect(heads.indexOf("PALM KERNEL OIL")).toBeLessThan(heads.indexOf("CHEESE"));
    await expect(page.locator("td").filter({ hasText: /^(Complete|Partial|Exception)$/ }).first()).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("e132-pivot.png") });
  });
});
