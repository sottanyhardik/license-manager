import { expect, test } from "@playwright/test";
import { signIn } from "./realApi";

/**
 * Regression guard for the first-keystroke loss in workspace MasterForm drawers: reporting "dirty" to the parent on the
 * first input used to revert the controlled input (React runs the capture and bubble listeners with a microtask between
 * them), so the first typed character vanished. jsdom cannot reproduce that ordering, so this runs in a real browser.
 * Opt-in; isolated test DB only (it types but never saves).
 */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");

test("the first typed character is kept in a workspace master drawer", async ({ page }) => {
  await signIn(page);
  await page.goto("/masters/companies/create", { waitUntil: "networkidle" });
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  const iec = dialog.getByRole("textbox", { name: /^iec/i }).first();
  await iec.click();
  await iec.pressSequentially("ABC123", { delay: 40 });
  await expect(iec).toHaveValue("ABC123");
  // Leaving a dirty form still asks once.
  let prompts = 0;
  page.on("dialog", async d => { if (d.type() === "confirm") { prompts++; await d.dismiss(); } });
  await page.keyboard.press("Escape");
  await expect.poll(() => prompts).toBe(1);
  await expect(dialog).toBeVisible();
});
