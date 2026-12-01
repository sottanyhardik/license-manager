import { expect, test } from "@playwright/test";

const license = {
    id: 2510,
    license_number: "3411008089",
    license_date: "2025-01-01",
    license_expiry_date: "2027-01-01",
    balance_cif: "2341955.72",
    is_active: true,
    status: "Active",
};
const user = { id: 1, username: "plan.qa", is_superuser: true, roles: ["LICENSE_MANAGER"] };
const olivePlan = {
    id: 100,
    import_item: 10,
    item_name: 127,
    planning_item_name: "OLIVE OIL",
    planned_quantity: "180000.000",
    planned_cif_fc: "990000.00",
    unit_price: "5.50",
    split_percentage: "50.00",
    percentage_theoretical_quantity: "425810.130",
    percentage_theoretical_cif: "2341955.72",
    reconciliation_status: "PARTIALLY_UTILIZED",
    percentage_utilization: {
        target_quantity: "425810.130",
        target_cif: "2341955.72",
        utilized_quantity: "74107.620",
        utilized_cif: "407591.91",
        remaining_quantity: "351702.510",
        remaining_cif: "1934363.81",
        over_utilized: false,
        issue: null,
    },
};

for (const viewport of [
    { name: "desktop", width: 1440, height: 960 },
    { name: "compact desktop", width: 1024, height: 800 },
    { name: "mobile", width: 390, height: 844 },
]) {
    test(`reconciles the expanded Olive Oil entitlement on ${viewport.name}`, async ({ page }, testInfo) => {
        await page.addInitScript((activeUser) => {
            localStorage.setItem("access", "plan-qa-access-token");
            localStorage.setItem("refresh", "plan-qa-refresh-token");
            localStorage.setItem("user", JSON.stringify(activeUser));
        }, user);
        await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
            const path = new URL(route.request().url()).pathname;
            if (route.request().method() !== "GET") return route.abort();
            const json = (body: unknown) => route.fulfill({ json: body });
            if (path.endsWith("/auth/me/")) return json(user);
            if (path.endsWith("/balance-ledger/")) return json(null);
            if (path.endsWith("/overview-summary/")) return json(license);
            if (path.endsWith("/licenses/")) return json({ count: 1, results: [license], list_display: ["license_number"] });
            if (path.endsWith("/licenses/2510/")) return json({
                ...license,
                import_license: [],
                export_license: [],
                operational_reconciliation: {
                    license_total_cif: "2341955.72",
                    actual_boe_cif: "407591.91",
                    actual_allotment_cif: "0.00",
                    total_actual_cif: "407591.91",
                    actual_balance_cif: "1934363.81",
                    new_planned_cif: "990000.00",
                    total_accounted_cif: "1397591.91",
                    final_balance_cif: "944363.81",
                    overdrawn_cif: "0.00",
                },
                plan_utilization: [{
                    group_id: 10,
                    description: "Vegetable Oil",
                    serials: [1],
                    member_ids: [10],
                    item_names: [{ id: 127, name: "OLIVE OIL" }],
                    available_quantity: "777512.640",
                    total_quantity: "851620.260",
                    total_utilized_qty: "74107.620",
                    balance_qty: "597512.640",
                    balance_cif_fc: "2341955.72",
                    has_plan: true,
                    original_quantity: "180000.000",
                    original_cif_fc: "990000.00",
                }],
            });
            if (path.endsWith("/license-item-plans/")) return json([olivePlan]);
            return json({ count: 0, results: [] });
        });

        await page.setViewportSize(viewport);
        await page.goto("/licenses/2510/overview?tab=planning");

        const row = page.getByRole("row").filter({ hasText: "Planning Item:" }).filter({ hasText: "OLIVE OIL" });
        const fields = [
            ["Percentage Target Qty", "425,810.130"],
            ["Percentage Target CIF", "$2,341,955.72"],
            ["Utilized Qty", "74,107.620"],
            ["Utilized CIF", "$407,591.91"],
            ["Remaining Qty", "351,702.510"],
            ["Remaining CIF", "$1,934,363.81"],
            ["Unit Price", "$5.50"],
        ];
        await row.evaluate((element) => {
            element.scrollIntoView({ block: "center", inline: "nearest" });
            const scrollContainer = element.closest(".overflow-x-auto");
            if (scrollContainer) scrollContainer.scrollLeft = 0;
        });
        for (const [label, value] of fields) {
            const field = row.locator("dl > div").filter({ has: page.getByText(label, { exact: true }) });
            const displayed = field.getByText(value, { exact: true });
            await expect(displayed).toBeVisible();
            // Check the rendered text, since the definition's grid cell may
            // extend beyond the mobile table's scroll region.
            const fits = await displayed.evaluate((element) => {
                const range = document.createRange();
                range.selectNodeContents(element);
                const valueRect = range.getBoundingClientRect();
                const scrollRect = element.closest(".overflow-x-auto")?.getBoundingClientRect();
                return scrollRect && valueRect.left >= scrollRect.left && valueRect.right <= scrollRect.right;
            });
            expect(fits, `${label} should fit within the visible table`).toBe(true);
        }

        const columns = row.locator("dl").evaluate((grid) => getComputedStyle(grid).gridTemplateColumns.split(" ").length);
        expect(await columns).toBeGreaterThanOrEqual(viewport.name === "mobile" ? 2 : 4);
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
        await page.screenshot({ path: testInfo.outputPath(`plan-utilization-${viewport.name}.png`), animations: "disabled" });

        const collapse = page.getByRole("button", { name: "Collapse 1 planning item for Vegetable Oil" });
        await expect(collapse).toHaveAttribute("aria-expanded", "true");
        await collapse.click();
        await expect(row).toHaveCount(0);
        const expand = page.getByRole("button", { name: "Expand 1 planning item for Vegetable Oil" });
        await expect(expand).toHaveAttribute("aria-expanded", "false");
        await expand.click();
        await expect(row).toBeVisible();
        await page.getByRole("button", { name: "Edit planning for Vegetable Oil" }).click();
        await page.getByRole("button", { name: "Cancel", exact: true }).click();
        const confirmation = page.waitForEvent("dialog").then(async (dialog) => {
            const message = dialog.message();
            await dialog.dismiss();
            return message;
        });
        await page.getByRole("button", { name: "Delete plan for Vegetable Oil" }).click();
        expect(await confirmation).toContain('Delete the plan for "Vegetable Oil"?');
        await expect(row).toBeVisible();
    });
}
