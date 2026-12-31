import { expect, test } from "@playwright/test";
import { installFakeDirectoryPicker, savedPackageFiles } from "./fakeDirectoryPicker";
const realBackendEnabled = process.env.LM_REAL_E2E === "1";
const licence = "3411008090";

test("downloads selected deterministic ledger package", async ({ page }) => {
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
  const input = page.getByLabel("Include License Numbers"); await input.fill(licence); await input.press("Enter");
  await page.waitForLoadState("networkidle");
  await page.getByText("Loading license-wise ledger").waitFor({ state: "hidden", timeout: 15000 });
  await page.getByRole("checkbox", { name: `Select licence ${licence}` }).check();
  await page.getByRole("button", { name: "Choose destination folder and start package download" }).click();
  expect(await savedPackageFiles(page)).toContain(`${licence}.pdf`);
});
