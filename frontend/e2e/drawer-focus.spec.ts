import { expect, test, type Page } from "@playwright/test";
import { setup } from "./consolidationMocks";

/**
 * Keyboard behaviour of the drawers: focus moves in on open, Tab stays inside, the Tab order follows
 * the visual order, and Escape closes and returns focus to the control that opened the drawer.
 * Uses the same mocked API as the visual pass (no real backend or data).
 */

type Stop = { tag: string; name: string; y: number; x: number; inDialog: boolean };

async function activeStop(page: Page): Promise<Stop> {
  return page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    if (!el || el === document.body) return { tag: "BODY", name: "", y: 0, x: 0, inDialog: false };
    const r = el.getBoundingClientRect();
    const name = (el.getAttribute("aria-label") || el.textContent || el.getAttribute("placeholder") || el.id || "").trim().replace(/\s+/g, " ").slice(0, 40);
    return { tag: `${el.tagName.toLowerCase()}${el.getAttribute("role") ? `[${el.getAttribute("role")}]` : ""}`, name, y: Math.round(r.top), x: Math.round(r.left), inDialog: !!el.closest('[role="dialog"]') };
  });
}

/** Presses Tab until focus returns to the first stop (one full cycle) or `max` presses. */
async function tabCycle(page: Page, max = 40): Promise<Stop[]> {
  const stops: Stop[] = [await activeStop(page)];
  for (let i = 0; i < max; i++) {
    await page.keyboard.press("Tab");
    const s = await activeStop(page);
    if (s.tag === stops[0].tag && s.name === stops[0].name && s.x === stops[0].x && s.y === stops[0].y) break;
    stops.push(s);
  }
  return stops;
}

const drawers: Array<{ name: string; open: (p: Page) => Promise<void>; trigger?: (p: Page) => ReturnType<Page["getByRole"]> }> = [
  { name: "masters add", open: async (p) => { await p.goto("/masters/companies", { waitUntil: "networkidle" }); await p.getByRole("button", { name: /add new/i }).click(); }, trigger: (p) => p.getByRole("button", { name: /add new/i }) },
  { name: "masters edit", open: async (p) => { await p.goto("/masters/companies", { waitUntil: "networkidle" }); await p.getByTitle("Edit").first().click(); }, trigger: (p) => p.getByTitle("Edit").first() },
  { name: "users add", open: async (p) => { await p.goto("/admin/users", { waitUntil: "networkidle" }); await p.getByRole("button", { name: /add user/i }).first().click(); }, trigger: (p) => p.getByRole("button", { name: /add user/i }).first() },
  { name: "users edit", open: async (p) => { await p.goto("/admin/users", { waitUntil: "networkidle" }); await p.getByRole("button", { name: /^edit$/i }).first().click(); }, trigger: (p) => p.getByRole("button", { name: /^edit$/i }).first() },
  { name: "trade view", open: async (p) => { await p.goto("/trades", { waitUntil: "networkidle" }); await p.getByTitle("View Linked Purchase").first().click(); }, trigger: (p) => p.getByTitle("View Linked Purchase").first() },
];

for (const d of drawers) {
  test.describe(`drawer focus: ${d.name}`, () => {
    test.beforeEach(async ({ page }) => { await setup(page, {}); await page.setViewportSize({ width: 1440, height: 900 }); });

    test("moves focus into the drawer when it opens", async ({ page }) => {
      await d.open(page);
      await expect(page.getByRole("dialog")).toBeVisible();
      await page.waitForTimeout(300);
      expect((await activeStop(page)).inDialog).toBe(true);
    });

    test("keeps Tab and Shift+Tab inside the drawer", async ({ page }) => {
      await d.open(page);
      await expect(page.getByRole("dialog")).toBeVisible();
      await page.waitForTimeout(300);
      for (let i = 0; i < 25; i++) { await page.keyboard.press("Tab"); expect((await activeStop(page)).inDialog, `Tab #${i + 1}`).toBe(true); }
      for (let i = 0; i < 25; i++) { await page.keyboard.press("Shift+Tab"); expect((await activeStop(page)).inDialog, `Shift+Tab #${i + 1}`).toBe(true); }
    });

    test("tab order follows the visual order (top to bottom, left to right within a row)", async ({ page }, testInfo) => {
      await d.open(page);
      await expect(page.getByRole("dialog")).toBeVisible();
      await page.waitForTimeout(300);
      const stops = await tabCycle(page);
      await testInfo.attach("tab-order", { body: stops.map((s, i) => `${i + 1}. ${s.tag} "${s.name}" (x${s.x}, y${s.y})`).join("\n"), contentType: "text/plain" });
      console.log(`ORDER ${d.name}\n` + stops.map((s, i) => `  ${i + 1}. ${s.tag} "${s.name}" (x${s.x}, y${s.y})`).join("\n"));
      // Allow the close button (top right, normally last in DOM) and sticky footers to break pure geometry:
      // a stop may not jump UP the page by more than a row unless it wraps to the start of the cycle.
      const jumpsUp = stops.slice(1).filter((s, i) => s.y < stops[i].y - 24 && s.name !== "Close");
      expect(jumpsUp.map((s) => s.name), "stops that jump back up the page").toEqual([]);
    });

    test("Escape closes the drawer and returns focus to what opened it", async ({ page }) => {
      await d.open(page);
      await expect(page.getByRole("dialog")).toBeVisible();
      await page.waitForTimeout(300);
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toBeHidden();
      await page.waitForTimeout(200);
      const trigger = d.trigger!(page);
      await expect(trigger).toBeFocused();
    });
  });
}
