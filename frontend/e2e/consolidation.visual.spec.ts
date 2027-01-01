import { test, type Page } from "@playwright/test";
import fs from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { setup } from "./consolidationMocks";

/**
 * Visual pass over the consolidated screens (reports hub, sidebar, drawers, licence overview).
 * Mocked API with small invented data: nothing here touches a real backend or real records.
 * Output: docs/ui-ux/screenshots/consolidation/*.png and notes.json (console errors, unmocked URLs).
 */
// THEME=dark npx playwright test ... captures dark mode (files get a -dark suffix and a colour-contrast axe check is added).
const THEME = process.env.THEME === "dark" ? "dark" : "light";
const SUFFIX = THEME === "dark" ? "-dark" : "";
const OUT = "../docs/ui-ux/screenshots/consolidation";

const shots: Array<{ name: string; path: string; prep?: (page: Page) => Promise<void>; only?: string }> = [
  { name: "reports-hub", path: "/reports" },
  { name: "sidebar-imports-open", path: "/dashboard", only: "1440", prep: async (p) => { await p.getByTestId("app-sidebar").getByRole("button", { name: "Imports" }).click(); } },
  { name: "sidebar-reports-open", path: "/dashboard", only: "1440", prep: async (p) => { await p.getByTestId("app-sidebar").getByRole("button", { name: "Reports" }).click(); } },
  { name: "reports-item-report", path: "/reports/item-report" },
  { name: "header-mobile-nav", path: "/dashboard", only: "390", prep: async (p) => { await p.getByRole("button", { name: "Open navigation menu" }).click(); } },
  { name: "masters-companies-list", path: "/masters/companies" },
  { name: "masters-companies-add-drawer", path: "/masters/companies", prep: async (p) => { await p.getByRole("button", { name: /add new/i }).click(); } },
  { name: "users-list", path: "/admin/users" },
  { name: "users-create-drawer", path: "/admin/users/create" },
  { name: "users-edit-drawer", path: "/admin/users/2/edit" },
  { name: "allotments-create-drawer", path: "/allotments/create" },
  { name: "trades-list", path: "/trades" },
  { name: "trades-linked-view-drawer", path: "/trades", prep: async (p) => { await p.getByTitle("View Linked Purchase").first().click(); } },
  { name: "licence-overview-items", path: "/licenses/5/overview?tab=items" },
  { name: "licence-overview-items-usage", path: "/licenses/5/overview?tab=items", prep: async (p) => { await p.getByRole("button", { name: /usage of plastic film/i }).click(); } },
  { name: "licence-overview-top", path: "/licenses/5/overview" },
  { name: "ledger-list", path: "/license-ledger" },
  { name: "reconciliation", path: "/reconciliation" },
];

for (const vp of [{ tag: "1440", width: 1440, height: 900 }, { tag: "390", width: 390, height: 844 }]) {
  test.describe(`consolidation visual ${vp.tag}`, () => {
    const notes: Record<string, unknown> = {};
    test.afterAll(() => { fs.writeFileSync(`${OUT}/notes-${vp.tag}${SUFFIX}.json`, JSON.stringify(notes, null, 2)); });
    for (const shot of shots.filter((x) => !x.only || x.only === vp.tag)) {
      test(shot.name, async ({ page }) => {
        const ctx = await setup(page, notes, THEME);
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.goto(shot.path, { waitUntil: "networkidle" });
        await page.waitForTimeout(400);
        try { if (shot.prep) { await shot.prep(page); await page.waitForTimeout(600); } }
        catch (e) { (notes[`${shot.name}-prep-error`] as unknown) = String(e).slice(0, 300); }
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        (notes[`${shot.name}-horizontal-overflow-px`] as unknown) = overflow;
        if (THEME === "dark") {
          const axe = await new AxeBuilder({ page }).withRules(["color-contrast"]).analyze();
          (notes[`${shot.name}-contrast`] as unknown) = axe.violations.flatMap((v) => v.nodes.map((n) => `${n.target.join(" ")} :: ${(n.any[0]?.message ?? "").slice(0, 110)}`)).slice(0, 12);
        }
        await page.screenshot({ path: `${OUT}/${shot.name}-${vp.tag}${SUFFIX}.png`, fullPage: false });
        ctx.flush(shot.name);
      });
    }
  });
}
