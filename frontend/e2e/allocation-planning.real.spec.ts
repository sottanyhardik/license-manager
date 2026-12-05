import { expect, test, type Locator, type Page } from "@playwright/test";
import ExcelJS from "exceljs";

type Reference = { id: number } | number;
type LicenceFixture = {
    id: number;
    license_date: string;
    license_expiry_date: string;
    exporter: Reference;
    port: Reference;
    scheme_code: Reference;
    notification_number: Reference;
    purchase_status: Reference;
    import_license: { id: number; description: string }[];
};

type CommittedLine = {
    id: number;
    import_item: number;
    item_name: number;
    planned_quantity: string;
    planned_cif_fc: string;
    boe_used_quantity: string;
    boe_used_cif: string;
    unlinked_allotment_quantity: string;
    unlinked_allotment_cif: string;
    effective_remaining_quantity: string;
    effective_remaining_cif: string;
    allocation_provenance: { allocation_run_id?: number; source_item_ids?: number[]; target_item_id?: number };
};

function fk(value: Reference) {
    return typeof value === "number" ? value : value.id;
}

async function api<T>(page: Page, path: string, body?: unknown): Promise<T> {
    const result = await page.evaluate(async ({ path, body }) => {
        const response = await fetch(`/api/${path}`, {
            method: body === undefined ? "GET" : "POST",
            headers: { Authorization: `Bearer ${localStorage.getItem("access")}`, "Content-Type": "application/json" },
            body: body === undefined ? undefined : JSON.stringify(body),
        });
        const contentType = response.headers.get("content-type") || "";
        const payload = contentType.includes("json") ? await response.json() : contentType;
        return { ok: response.ok, status: response.status, payload };
    }, { path, body });
    expect(result.ok, `${path} returned ${result.status} ${JSON.stringify(result.payload)}`).toBe(true);
    return result.payload as T;
}

async function pick(page: Page, input: Locator, text: string) {
    await input.fill(text);
    await page.getByRole("option", { name: text }).click({ timeout: 12_000 });
}

async function readPlans(page: Page, licenceId: number) {
    const plans = await api<CommittedLine[] | { results: CommittedLine[] }>(page, `license-item-plans/?license=${licenceId}`);
    return Array.isArray(plans) ? plans : plans.results;
}

async function createBoe(page: Page, input: { number: string; source: string; target: string; quantity: string; cif: string }) {
    await page.goto("/bill-of-entries/create");
    await page.locator("#field-bill_of_entry_number").fill(input.number);
    await pick(page, page.locator("#field-planning_target_item"), input.target);
    await page.getByRole("heading", { name: "Item Details", exact: true }).locator("..").getByRole("button", { name: "Add Item" }).click();
    await pick(page, page.locator("#nested-item_details-0-sr_number"), input.source);
    await page.locator("#nested-item_details-0-qty").fill(input.quantity);
    await page.locator("#nested-item_details-0-cif_inr").fill("845.00");
    await page.locator("#nested-item_details-0-cif_fc").fill(input.cif);
    const request = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/bill-of-entries/"
        && response.request().method() === "POST");
    await page.getByRole("button", { name: "Create", exact: true }).click();
    const response = await request;
    expect(response.status(), await response.text()).toBe(201);
    return (await response.json() as { id: number }).id;
}

async function createAllotment(page: Page, input: { company: string; target: string; invoice: string }) {
    await page.goto("/allotments/create");
    await pick(page, page.locator("#field-company"), input.company);
    await page.locator("#field-item_name").fill(input.target);
    await pick(page, page.locator("#field-planning_target_item"), input.target);
    await page.locator("#field-required_quantity").fill("12");
    await page.locator("#field-exchange_rate").fill("84.50");
    await page.locator("#field-cif_fc").fill("24");
    await page.locator("#field-invoice").fill(input.invoice);
    const request = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/allotments/"
        && response.request().method() === "POST");
    await page.getByRole("button", { name: "Create", exact: true }).click();
    const response = await request;
    expect(response.status(), await response.text()).toBe(201);
    return (await response.json() as { id: number }).id;
}

async function verifyPivotAndExcel(
    page: Page,
    normCode: string,
    expected: { name: string; quantity: string; cif: string }[],
    debit?: { target: number; quantity: number; cif: number },
) {
    await page.goto("/reports/item-pivot");
    await page.getByRole("button", { name: new RegExp(`^\\s*${normCode}\\b`) }).first().click();
    const summary = page.getByRole("heading", { name: "TOTAL SUMMARY — ALL NOTIFICATIONS" }).locator("../..").locator("..");
    await expect(summary).toBeVisible();
    const screenValues = new Map<string, Record<string, number>>();
    const columns = await summary.getByRole("row").nth(1).getByRole("columnheader").allTextContents();
    const metrics = ["PLAN QTY", "PLANNED CIF", ...(debit ? ["DEBITED QTY", "DEBITED CIF"] : [])];
    for (const [index, target] of expected.entries()) {
        const row = summary.getByRole("row").filter({ has: page.getByRole("link", { name: target.name, exact: true }) });
        await expect(row).toBeVisible();
        const cells = await row.getByRole("cell").allTextContents();
        const values = Object.fromEntries(metrics.map((metric) => [metric, Number(cells[4 + columns.indexOf(metric)]?.replaceAll(",", ""))]));
        expect(values).toEqual({
            "PLAN QTY": Number(target.quantity),
            "PLANNED CIF": Number(target.cif),
            ...(debit && { "DEBITED QTY": debit.target === index ? debit.quantity : 0, "DEBITED CIF": debit.target === index ? debit.cif : 0 }),
        });
        screenValues.set(target.name, values);
    }
    const downloading = page.waitForEvent("download");
    await page.getByRole("button", { name: "Excel", exact: true }).click();
    const download = await downloading;
    const workbook = new ExcelJS.Workbook();
    await workbook.xlsx.readFile((await download.path())!);
    const sheet = workbook.getWorksheet("TOTAL_Summary");
    expect(sheet).toBeDefined();
    const xlsxHeaders = new Map<string, number>();
    sheet!.getRow(1).eachCell((cell, column) => xlsxHeaders.set(cell.text, column));
    const checked = new Set<string>();
    sheet!.eachRow((row) => {
        const name = row.getCell(1).text;
        const onScreen = screenValues.get(name);
        if (!onScreen) return;
        for (const metric of metrics) expect(row.getCell(xlsxHeaders.get(metric)!).value).toBe(onScreen[metric]);
        checked.add(name);
    });
    expect(checked.size).toBe(expected.length);
}

async function verifyItemReportExcel(
    page: Page,
    normCode: string,
    licenceNumber: string,
    source: string,
    hsn: string,
    expected: { totalQty: number; debitQty: number; debitCif: number; plannedCif: number },
) {
    await page.goto(`/reports/item-report?norms=${normCode}&license_numbers=${licenceNumber}&min_balance=0&planning_status=all`);
    await page.getByRole("tab", { name: "By import item" }).click();
    const table = page.getByRole("table", { name: "Licence import items" });
    const sourceRow = table.getByRole("row").filter({ has: page.getByRole("cell", { name: source, exact: true }) });
    const search = page.getByRole("searchbox", { name: "Product description or HSN code" });
    const searchingHsn = page.waitForResponse((response) => {
        const url = new URL(response.url());
        return url.pathname === "/api/reports/item-report/" && url.searchParams.get("search") === hsn;
    });
    await search.fill(hsn);
    expect((await searchingHsn).ok()).toBe(true);
    await expect(sourceRow).toBeVisible();
    await search.fill(source);
    await expect(table.locator("tbody tr")).toHaveCount(1);
    const [totalQty, debitQty, debitCif, balanceQty, , plannedCif] = (await sourceRow.getByRole("cell").allTextContents()).slice(-6)
        .map((cell) => Number(cell.replaceAll(",", "")));
    expect({ totalQty, debitQty, debitCif, balanceQty, plannedCif }).toEqual({
        ...expected, balanceQty: expected.totalQty - expected.debitQty,
    });
    const downloading = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export Excel" }).click();
    const workbook = new ExcelJS.Workbook();
    await workbook.xlsx.readFile((await (await downloading).path())!);
    const sheet = workbook.getWorksheet("Item Report")!;
    expect(sheet.getCell("G2").value).toBe(source);
    const exported = sheet.getRow(2);
    expect([8, 9, 10, 11, 13].map((column) => exported.getCell(column).value))
        .toEqual([totalQty, debitQty, debitCif, balanceQty, plannedCif]);
    expect(exported.getCell(3).numFmt).toBe("dd-mm-yyyy");
}

test.describe("Generic allocation in unified Planning with real saved data", () => {
    test.skip(process.env.LM_REAL_E2E !== "1", "Requires the disposable local real-browser harness.");

    test("commits two configurations and reconciles BOE, allotment, reports and Excel against saved plans", async ({ page }) => {
        test.setTimeout(180_000);
        page.setDefaultTimeout(12_000);
        await page.goto("/login");
        await page.locator("#login-username").fill(process.env.LM_USERNAME || "hardik");
        await page.locator("#login-password").fill(process.env.LM_PASSWORD || "admin@123");
        await page.getByRole("button", { name: "Sign in" }).click();
        await page.waitForURL("**/dashboard");

        const token = Date.now().toString().slice(-6);
        const normCode = `ZX${token}`;
        const licenseNumber = `3479${token}`;
        await page.goto("/masters/sion-classes/create");
        await page.locator("#field-norm_class").fill(normCode);
        await page.locator("#field-description").fill("Generic allocation browser norm");
        await pick(page, page.locator("#field-head_norm"), "E2E Browser SION");
        const active = page.locator("#switch-is_active");
        if (await active.getAttribute("aria-checked") === "false") await active.click();
        await expect(active).toHaveAttribute("aria-checked", "true");
        for (const [section, description] of [["export_norm", "Generic shipments"], ["import_norm", "Generic raw materials"]]) {
            const heading = section === "export_norm" ? "Export Norm" : "Import Norm";
            await page.getByRole("heading", { name: heading, exact: true }).locator("..").getByRole("button", { name: "Add Item" }).click();
            await page.locator(`#nested-${section}-0-description`).fill(description);
            await page.locator(`#nested-${section}-0-quantity`).fill("1");
            await page.locator(`#nested-${section}-0-unit`).fill("kg");
            if (section === "import_norm") await page.locator("#nested-import_norm-0-serial_number").fill("1");
        }
        const createdNorm = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/masters/sion-classes/" && response.request().method() === "POST", { timeout: 15_000 });
        await page.getByRole("button", { name: "Create", exact: true }).click();
        const normResponse = await createdNorm;
        expect(normResponse.status(), await normResponse.text()).toBe(201);
        const norm = await normResponse.json() as { id: number };

        // Provision raw licence/source fixtures. The browser configures and executes both allocations through Planning.
        const sourceNames = ["Fluted transit sheet", "Folded transit sheet", "Woven spacer roll", "Coated spacer roll"]
            .map((name) => `${name} ${token}`);
        const targetNames = ["North transit supply", "South transit supply", "Amber spacer supply", "Cobalt spacer supply"]
            .map((name) => `${name} ${token}`);
        const targets: { id: number }[] = [];
        for (const name of targetNames) {
            targets.push(await api(page, "masters/item-names/", {
                name, norms: [norm.id], sion_norm_class: norm.id, is_active: true,
            }));
        }
        const seed = await api<LicenceFixture>(page, "licenses/2509/");
        const hsCode = await api<{ id: number }>(page, "masters/hs-codes/", {
            hs_code: `99${token}`, product_description: "Generic browser fixture material",
        });
        const licence = await api<LicenceFixture>(page, "licenses/", {
            license_number: licenseNumber,
            license_date: seed.license_date,
            license_expiry_date: seed.license_expiry_date,
            exporter: fk(seed.exporter),
            port: fk(seed.port),
            scheme_code: fk(seed.scheme_code),
            notification_number: fk(seed.notification_number),
            purchase_status: fk(seed.purchase_status),
            export_license: [{ norm_class: norm.id, description: "Generic packaged export", net_quantity: "500", unit: "kg", cif_fc: "1600", item: targets[0].id }],
            import_license: sourceNames.map((description, index) => ({
                serial_number: index + 1, hs_code: hsCode.id, description, items: [targets[index].id],
                quantity: index < 2 ? "100" : "120", cif_fc: "300", unit: "kg",
            })),
        });

        await page.goto("/planning?view=rules");
        await page.getByRole("textbox", { name: "Search SION norms" }).fill(normCode);
        await page.getByRole("button", { name: `Expand SION norm ${normCode}` }).click();
        await page.getByRole("tab", { name: "Allocation", exact: true }).click();
        const designer = page.getByLabel("Generic allocation designer");
        await pick(page, designer.getByRole("combobox", { name: "Allocation licence" }), licenseNumber);
        await expect(page).toHaveURL(new RegExp(`sion=${normCode}`));

        const cases = [
            { index: 0, percentages: ["30", "40"], rates: ["2", "3"], priorities: [2, 1], basis: "Initial total import quantity", shortfall: "Keep unallocated", min: "0", max: "4", expected: [["30.000", "60.00"], ["40.000", "120.00"]] },
            { index: 2, percentages: ["20", "40"], rates: ["3", "4"], priorities: [5, 3], basis: "Initial total import CIF", shortfall: "Manual review", min: "1", max: "5", expected: [["20.000", "60.00"], ["30.000", "120.00"]] },
        ] as const;
        const committed: { run: number; source: number; target: number; name: string; quantity: string; cif: string }[] = [];

        for (const scenario of cases) {
            const { index } = scenario;
            await designer.getByRole("button", { name: "New configuration" }).click();
            await designer.getByRole("textbox", { name: "Configuration name" }).fill(`Generic allocation ${index + 1}`);
            await designer.getByLabel("Percentage basis").selectOption({ label: scenario.basis });
            await designer.getByLabel("Shortfall").selectOption({ label: scenario.shortfall });
            await designer.getByRole("button", { name: "New logical group" }).click();
            await designer.getByRole("textbox", { name: "Group name" }).fill(`Browser materials ${index + 1}`);
            for (const description of sourceNames.slice(index, index + 2))
                await pick(page, designer.getByRole("combobox", { name: "Group members" }), description);
            await designer.getByRole("button", { name: "Create group" }).click();
            await expect(designer.getByText(`Browser materials ${index + 1} · 2 items`)).toBeVisible();

            for (const targetIndex of [0, 1] as const) {
                const row = designer.getByRole("group", { name: `Target ${targetIndex + 1}`, exact: true });
                await pick(page, row.getByRole("combobox", { name: `Target ${targetIndex + 1} reporting item` }), targetNames[index + targetIndex]);
                await row.getByLabel("Percentage", { exact: true }).fill(scenario.percentages[targetIndex]);
                if (targetIndex === 1) await row.getByLabel("Rate", { exact: true }).fill(scenario.rates[targetIndex]);
                await row.getByLabel("Priority", { exact: true }).fill(String(scenario.priorities[targetIndex]));
                await row.getByLabel("Minimum rate").fill("1");
                await row.getByLabel("Maximum rate").fill("6");
            }
            await designer.getByRole("button", { name: "Add band" }).click();
            const band = designer.getByRole("group", { name: "Price band 1" });
            await band.getByLabel("Minimum price").fill(scenario.min);
            await band.getByLabel("Maximum price").fill(scenario.max);
            await band.getByLabel("Target rate").fill(scenario.rates[0]);
            await band.getByLabel("Maximum rate").fill("6");
            await designer.getByRole("button", { name: "Save draft" }).click();
            const firstSource = licence.import_license.find((item) => item.description === sourceNames[index]);
            expect(firstSource).toBeDefined();
            await pick(page, designer.getByRole("combobox", { name: "Run source import item" }), sourceNames[index]);
            await designer.getByRole("button", { name: "Simulate" }).click();
            const explanation = page.getByRole("region", { name: "Allocation simulation result" });
            await expect(explanation.getByRole("heading", { name: "Simulation result" })).toBeVisible();
            await expect(explanation.getByRole("row", { name: new RegExp(`Target 1 ${scenario.expected[0][0]} ${scenario.expected[0][1]}`) })).toBeVisible();
            await expect(explanation.getByRole("columnheader", { name: "Calculation" })).toBeVisible();
            await expect(explanation.getByText("Quantity difference", { exact: false }).locator("..")).toContainText("0.000");
            await expect(explanation.getByText("Cif difference", { exact: false }).locator("..")).toContainText("0.00");

            await designer.getByRole("button", { name: "Publish", exact: true }).click();
            const savedRun = page.waitForResponse((response) => response.url().includes("/commit-run/") && response.request().method() === "POST");
            await designer.getByRole("button", { name: "Commit allocation run" }).click();
            const runResponse = await savedRun;
            expect(runResponse.status(), await runResponse.text()).toBe(201);
            const { run } = await runResponse.json() as { run: number };
            await expect(explanation.getByRole("heading", { name: `Committed allocation run ${run}` })).toBeVisible();
            const savedResults = designer.getByRole("region", { name: "Saved planning results" });
            for (const [targetIndex, [quantity, cif]] of scenario.expected.entries()) {
                const name = targetNames[index + targetIndex];
                committed.push({ run, source: firstSource!.id, target: targets[index + targetIndex].id, name, quantity, cif });
                await expect(savedResults.getByRole("row").filter({ hasText: name })).toContainText(sourceNames[index]);
            }
        }

        const links = page.getByRole("link", { name: "View licence planning results" });
        await links.click();
        await expect(page.getByRole("tab", { name: "Planning", selected: true })).toBeVisible();
        const rows = await readPlans(page, licence.id);
        for (const expected of committed) {
            const row = rows.find((plan) => plan.allocation_provenance.allocation_run_id === expected.run && plan.item_name === expected.target);
            expect(row).toMatchObject({
                import_item: expected.source,
                item_name: expected.target,
                planned_quantity: expected.quantity,
                planned_cif_fc: expected.cif,
                allocation_provenance: expect.objectContaining({ source_item_ids: [expected.source], target_item_id: expected.target }),
            });
        }
        await test.step("Compare committed target quantities and CIF in Item Pivot and its Excel download", async () => {
            await verifyPivotAndExcel(page, normCode, committed);
        });
        await test.step("Verify planned and unplanned source rows in Item Report", async () => {
            await page.goto(`/reports/item-report?norms=${normCode}&license_numbers=${licenseNumber}&min_balance=0&planning_status=all`);
            await page.getByRole("tab", { name: "By import item" }).click();
            for (const description of sourceNames)
                await expect(page.getByRole("tabpanel", { name: "By import item" }).getByRole("cell", { name: description, exact: true })).toBeVisible();
        });
        const company = await api<{ name: string }>(page, `masters/companies/${fk(seed.exporter)}/`);
        for (const operation of [
            { index: 0, totalQty: 100, debitQty: 5, debitCif: 10 },
            { index: 2, totalQty: 120, debitQty: 4, debitCif: 13 },
        ]) {
            const { index, debitQty, debitCif, totalQty } = operation;
            if (index > 0) {
                // Each wave loads the real app and data in rapid succession.
                // Let the prior wave's requests age out of Django's one-minute
                // burst window before repeating the entire flow.
                await test.step("Wait for the API burst window to roll over", async () => {
                    await new Promise((resolve) => setTimeout(resolve, 60_000));
                });
            }
            const plan = committed[index];
            const target = targetNames[index];
            const source = sourceNames[index];
            const boeNumber = `BR${token}${index}`;
            const readPlan = async () => (await readPlans(page, licence.id)).find((row) => row.item_name === plan.target);
            const remaining = (allotQty = 0, allotCif = 0) => ({
                effective_remaining_quantity: (Number(plan.quantity) - debitQty - allotQty).toFixed(3),
                effective_remaining_cif: (Number(plan.cif) - debitCif - allotCif).toFixed(2),
            });
            const boeId = await test.step(`Debit the exact committed source for ${target}`, async () => {
                const id = await createBoe(page, {
                    number: boeNumber, source, target, quantity: String(debitQty), cif: debitCif.toFixed(2),
                });
                const document = await api<{ item_details: { id: number; sr_number: number; qty: number | string; cif_fc: number | string }[] }>(
                    page, `bill-of-entries/${id}/`,
                );
                expect(document.item_details).toHaveLength(1);
                expect(document.item_details[0]).toMatchObject({ id: expect.any(Number), sr_number: plan.source });
                expect(Number(document.item_details[0].qty)).toBe(debitQty);
                expect(Number(document.item_details[0].cif_fc)).toBe(debitCif);
                expect(await readPlan()).toMatchObject({
                    boe_used_quantity: debitQty.toFixed(3), boe_used_cif: debitCif.toFixed(2),
                    ...remaining(),
                });
                return id;
            });
            await test.step(`Reserve once and release a partial allotment for ${target}`, async () => {
                const allotmentId = await createAllotment(page, { company: company.name, target, invoice: `ALLOC-${token}-${index}` });
                await page.goto(`/allotments/${allotmentId}/allocate`);
                await page.getByRole("spinbutton", { name: "Min Available Qty" }).fill("0");
                await page.getByRole("spinbutton", { name: "Min Available Value" }).fill("0");
                const candidate = page.getByText(source, { exact: true }).locator("../../..");
                await expect(candidate).toContainText(`Plan Remaining Qty: ${remaining().effective_remaining_quantity}`);
                await candidate.getByPlaceholder("Qty").fill("3");
                await candidate.getByPlaceholder("Value").fill("6");
                const allocating = page.waitForResponse((response) => response.url().endsWith(`/allotment-actions/${allotmentId}/allocate-items/`));
                await candidate.getByRole("button", { name: "Confirm", exact: true }).dblclick();
                const allocationResponse = await allocating;
                expect(allocationResponse.ok(), await allocationResponse.text()).toBe(true);
                await expect(page.getByText(/Successfully allocated 3/).first()).toBeVisible();
                const allotment = await api<{ allotment_details: unknown[] }>(page, `allotments/${allotmentId}/`);
                expect(allotment.allotment_details).toHaveLength(1);
                expect(await readPlan()).toMatchObject({
                    unlinked_allotment_quantity: "3.000", unlinked_allotment_cif: "6.00",
                    ...remaining(3, 6),
                });
                await page.getByRole("button", { name: "Remove this allocation" }).click();
                await page.getByRole("button", { name: "Remove", exact: true }).click();
                await expect.poll(readPlan).toMatchObject({
                    unlinked_allotment_quantity: "0.000", unlinked_allotment_cif: "0.00",
                    ...remaining(),
                });
            });
            await test.step(`Match Item Pivot and Item Report exports to the debit for ${source}`, async () => {
                await verifyPivotAndExcel(page, normCode, committed, { target: index, quantity: debitQty, cif: debitCif });
                await verifyItemReportExcel(page, normCode, licenseNumber, source, `99${token}`, {
                    totalQty, debitQty, debitCif, plannedCif: Number(plan.cif) + Number(committed[index + 1].cif),
                });
            });
            await test.step(`Reverse BOE ${boeNumber} and restore both committed balances`, async () => {
                await page.goto(`/bill-of-entries/${boeId}`);
                await page.getByRole("button", { name: `More actions for BOE ${boeNumber}` }).click();
                await page.getByRole("menuitem", { name: "Delete", exact: true }).click();
                const deleting = page.waitForResponse((response) => response.url().includes(`/bill-of-entries/${boeId}/`)
                    && response.request().method() === "DELETE");
                await page.getByRole("button", { name: "Delete", exact: true }).click();
                expect((await deleting).status()).toBe(204);
                expect(await readPlan()).toMatchObject({
                    boe_used_quantity: "0.000", boe_used_cif: "0.00",
                    effective_remaining_quantity: plan.quantity, effective_remaining_cif: plan.cif,
                });
            });
        }
    });
});
