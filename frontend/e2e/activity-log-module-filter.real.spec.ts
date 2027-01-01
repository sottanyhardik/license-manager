import { expect, test } from "@playwright/test";
import { api, signIn } from "./realApi";

/** REAL BACKEND, disposable seeded DB only. The SION workspace History card links to /admin/activity-log?module=PIVOT_RULE. */
test.skip(process.env.LM_REAL_E2E !== "1", "Requires the isolated local browser harness.");

test("activity log opens pre-filtered by ?module=PIVOT_RULE and lists pivot rule audit rows", async ({ page }) => {
  await signIn(page);
  const S = Date.now().toString().slice(-6);
  const made = await api(page, "POST", "pivot-category-rules/", { norm_scope: "ZZ9", stage: 1, priority: 10, category: `AUDIT${S}`, condition: { op: "always" } });
  expect(made.status, made.text).toBe(201);

  await page.goto("/admin/activity-log?module=PIVOT_RULE", { waitUntil: "networkidle" });
  await expect(page.locator("#f-module")).toHaveValue("PIVOT_RULE");
  await expect(page.getByText("RULE_CREATED").first()).toBeVisible();
  await page.screenshot({ path: "../docs/sion-unification/e2e/09-activity-log-module-filter.png" });

  await api(page, "DELETE", `pivot-category-rules/${(made.json as any).id}/`);
});
