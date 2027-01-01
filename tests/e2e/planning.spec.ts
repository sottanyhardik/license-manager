import { test, expect, signIn, visit } from "./fixtures";
import { PLANNING } from "./routes";

test.beforeEach(async ({ page }) => { await signIn(page); });
for (const p of PLANNING) test(`planning route ${p} loads without errors`, async ({ page }) => { await visit(page, p); });
