import { test, expect, signIn, visit } from "./fixtures";
import { DASHBOARD } from "./routes";

test.beforeEach(async ({ page }) => { await signIn(page); });
for (const p of DASHBOARD) test(`dashboard route ${p} loads without errors`, async ({ page }) => { await visit(page, p); });
