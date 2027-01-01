import { test, expect, signIn, visit } from "./fixtures";
import { REPORTING } from "./routes";

test.beforeEach(async ({ page }) => { await signIn(page); });
for (const p of REPORTING) test(`reporting route ${p} loads without errors`, async ({ page }) => { await visit(page, p); });
