import { expect, test } from "@playwright/test";

test("bulk mapping polls a single confirmation and updates the selected row in place", async ({ page }) => {
    const user = { id: 1, username: "mapping.manager", roles: ["LICENSE_MANAGER", "REPORT_VIEWER"], is_superuser: false };
    await page.addInitScript((value) => {
        localStorage.setItem("access", "rule-bulk-access");
        localStorage.setItem("refresh", "rule-bulk-refresh");
        localStorage.setItem("user", JSON.stringify(value));
    }, user);
    await page.route((url) => url.pathname.startsWith("/api/"), (route) => route.fulfill({
        json: route.request().url().endsWith("/auth/me/") ? user : { results: [], count: 0 },
    }));
    await page.route("**/api/item-pivot/matching/item-name-mapping/import/approvals/?*", (route) => route.fulfill({
        json: { rows: [], total: 0, can_apply: true, counts: { import: 0, boe: 0, allotment: 0 } },
    }));

    await page.route("**/api/masters/sion-classes/?*", (route) => {
        const params = new URL(route.request().url()).searchParams;
        expect(params.get("is_active")).toBe("true");
        return route.fulfill({ json: { results: [{ id: 13, norm_class: "E132" }], next: null } });
    });

    const routePrefix = "**/api/item-pivot/matching/item-name-mapping/import/rule-bulk/";
    const item = { id: 153, name: "OLIVE OIL" };
    const palm = { id: 159, name: "PALM KERNEL OIL" };
    const rows = Array.from({ length: 25 }, (_, index) => ({
        id: index + 1, serial_number: index + 1, licence_number: "00042", description: `HDPE Film ${index + 1}`,
        hsn: "00390120", sions: ["E132"], items: [], status: "PENDING", duplicate_count: 1,
    }));
    let listingRequests = 0;
    let applyRequests = 0;
    let statusRequests = 0;
    let requestId = "";
    await page.route(`${routePrefix}search/**`, (route) => {
        listingRequests++;
        expect(route.request().method()).toBe("POST");
        expect(route.request().postDataJSON()).toEqual({
            logic: "and", conditions: [{ operator: "contains", value: "HDPE" }, { operator: "not_contains", value: "regrind" }],
            hsns: ["7607"], hsn_operator: "not_starts_with", norms: ["E132"],
        });
        return route.fulfill({ json: { snapshot: "snapshot", total: 25, rows, offset: 0, limit: 50, can_apply: true } });
    });
    const masterRequests: string[] = [];
    await page.route("**/api/masters/item-names/?*", (route) => {
        const params = new URL(route.request().url()).searchParams;
        const name = params.get("name") ?? "";
        const page = params.get("page") ?? "1";
        masterRequests.push(`${name}:${page}`);
        expect(params.get("is_active")).toBe("true");
        expect(params.get("page_size")).toBe("200");
        if (name === "failure") return route.fulfill({ status: 503, json: { detail: "Unavailable" } });
        if (name === "palm") return route.fulfill({ json: { results: [palm], next: null } });
        if (name === "missing") return route.fulfill({ json: { count: 0, results: [], next: null } });
        if (name === "oLiVe OiL" && page === "1") {
            return route.fulfill({ json: { count: 201, next: "?page=2", results: Array.from({ length: 200 }, (_, index) => ({
                id: 1000 + index, name: `OLIVE OIL GRADE ${index + 1}`,
            })) } });
        }
        return route.fulfill({ json: { count: 201, results: [item], next: null } });
    });
    await page.route(`${routePrefix}apply/**`, (route) => {
        if (route.request().method() === "POST") {
            applyRequests++;
            const body = route.request().postDataJSON();
            requestId = body.request_id;
            expect(body).toEqual({ snapshot: "snapshot", mode: "selected", ids: [8], excluded_ids: [], item_ids: [153, 159], request_id: expect.any(String) });
            return route.fulfill({ status: 202, json: { status: "QUEUED", request_id: requestId } });
        }
        statusRequests++;
        expect(new URL(route.request().url()).searchParams.get("request_id")).toBe(requestId);
        if (statusRequests === 1) {
            return route.fulfill({ json: { status: "PROCESSING", request_id: requestId, completed_batches: 1, batch_count: 2 } });
        }
        return route.fulfill({
            json: { status: "COMPLETED", request_id: requestId, item, items: [item, palm], updated_ids: [8], approved_ids: [8],
                unchanged_ids: [], excluded: [], failed: [] },
        });
    });

    await page.goto("/mapping");
    await page.getByRole("link", { name: "Bulk Product Mapping", exact: true }).click();
    await expect(page).toHaveURL(/\/mapping\/bulk$/);
    await page.getByRole("textbox", { name: "Description condition 1" }).fill("HDPE");
    await page.getByRole("button", { name: "Add description condition" }).click();
    await page.getByRole("combobox", { name: "Description operator 2" }).selectOption("not_contains");
    await page.getByRole("textbox", { name: "Description condition 2" }).fill("regrind");
    await page.getByRole("combobox", { name: "HSN match" }).selectOption("not_starts_with");
    await page.getByRole("textbox", { name: "HSN codes" }).fill("7607");
    await page.getByRole("combobox", { name: "SION norms" }).click();
    await page.getByRole("option", { name: "E132" }).click();
    await page.getByRole("button", { name: "Find matching items" }).click();
    await page.getByRole("checkbox", { name: "Select import item 8" }).check();
    const selector = page.getByRole("combobox", { name: "Item Name" });
    await selector.fill("failure");
    await expect(page.getByText("Could not load options. Change the search to try again.")).toBeVisible();
    await selector.fill("missing");
    await expect(page.getByText("No matching options")).toBeVisible();
    await selector.fill("oLiVe OiL");
    await expect(page.getByRole("listbox").getByRole("option")).toHaveCount(201);
    await expect(page.getByRole("option", { name: item.name, exact: true })).toBeVisible();
    await selector.press("End");
    await selector.press("Enter");
    await expect(page.getByRole("button", { name: "Confirm & apply to selected records" })).toBeEnabled();
    await selector.fill("palm");
    await page.getByRole("option", { name: palm.name }).click();
    expect(masterRequests).toContain("failure:1");
    expect(masterRequests.filter((request) => request !== "failure:1")).toEqual(["missing:1", "oLiVe OiL:1", "oLiVe OiL:2", "palm:1"]);
    const region = page.getByRole("region", { name: "Scrollable matching items" });
    const mountedRegion = await region.elementHandle();
    const scrollPosition = () => region.evaluate(({ scrollTop }) => scrollTop);
    await region.evaluate((element) => { element.scrollTop = 130; });
    const beforeConfirm = await scrollPosition();
    expect(beforeConfirm).toBeGreaterThan(0);
    await page.getByRole("button", { name: "Confirm & apply to selected records" }).click();
    await expect(page.getByText("Approval queued…")).toBeVisible();
    await expect(page.getByText("Approval processing… 1 of 2 batches complete.")).toBeVisible();
    await expect(page.getByRole("checkbox", { name: "Select import item 8" })).toHaveCount(0);
    await expect(page.getByText("1 updated · 0 approved with existing links · 0 excluded · 0 failed")).toBeVisible();
    expect(await scrollPosition()).toBe(beforeConfirm);
    expect(await region.evaluate((element, mounted) => element === mounted, mountedRegion)).toBe(true);
    expect(listingRequests).toBe(1);
    expect(applyRequests).toBe(1);
    expect(statusRequests).toBe(2);
});
