import { expect, test } from "@playwright/test";
import { installFakeDirectoryPicker, savedPackageFiles } from "./fakeDirectoryPicker";
const realBackendEnabled = process.env.LM_REAL_E2E === "1";
const licence = "3411008090";

test("deterministic package download preserves the canonical PDF filename", async ({ page }) => {
  test.skip(!realBackendEnabled, "Requires the isolated seeded browser harness.");
  test.setTimeout(120_000);
  await installFakeDirectoryPicker(page);
  await page.goto("/login");
  await page.locator("#login-username").fill(process.env.LM_USERNAME || "hardik");
  await page.locator("#login-password").fill(process.env.LM_PASSWORD || "admin@123");
  await page.getByRole("button", { name: "Sign in" }).click(); await page.waitForURL("**/dashboard");
  await page.goto("/license-ledger", { waitUntil: "networkidle" });
  await page.locator("#ledger-purchase-from").fill(""); await page.locator("#ledger-purchase-to").fill("");
  await page.waitForLoadState("networkidle");
  await page.getByText("Loading license-wise ledger").waitFor({ state: "hidden", timeout: 15000 });
  const numbers = page.getByLabel("Include License Numbers");
  await numbers.fill(licence); await numbers.press("Enter");
  await page.waitForLoadState("networkidle");
  await page.getByText("Loading license-wise ledger").waitFor({ state: "hidden", timeout: 15000 });
  await page.getByRole("checkbox", { name: `Select licence ${licence}` }).check();
  await page.getByRole("button", { name: "Choose destination folder and start package download" }).click();
  // The saved file keeps the canonical PDF filename and is a real PDF.
  expect(await savedPackageFiles(page)).toContain(`${licence}.pdf`);
  const head = await page.evaluate(
    async (name) => (await (window as unknown as { __lmFiles: Record<string, Blob> }).__lmFiles[name].text()).slice(0, 5),
    `${licence}.pdf`,
  );
  expect(head).toBe("%PDF-");
});
