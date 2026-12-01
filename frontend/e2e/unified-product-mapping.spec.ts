import { expect, test } from "@playwright/test";

for (const mode of ["single", "bulk"] as const) {
  test(`BOE & Allotment confirms ${mode} mapping with one write and no queue reload`, async ({ page }) => {
    const user = { id: 1, username: "mapping.manager", roles: ["LICENSE_MANAGER", "REPORT_VIEWER"], is_superuser: false };
    await page.addInitScript((value) => {
      localStorage.setItem("access", "mapping-test-access-token");
      localStorage.setItem("refresh", "mapping-test-refresh-token");
      localStorage.setItem("user", JSON.stringify(value));
    }, user);
    await page.route((url) => url.pathname.startsWith("/api/"), (route) => route.fulfill({
      json: route.request().url().endsWith("/auth/me/") ? user : { results: [], count: 0 },
    }));

    const approvals = "**/api/item-pivot/matching/item-name-mapping/import/approvals/";
    const identity = { item_id: null, description: "SODA ASH", hsn: "" };
    const planningItem = { id: 7, name: "SODA ASH" };
    const source = { id: 1, document_id: 1, import_item_id: 9, source_revision: 0, serial_number: 2,
      licence_number: "00042", hsn: "00123456", product_name: "SODA ASH", identity, planning_item: null, status: "PENDING" };
    const rows = [{ ...source, kind: "boe", number: "BOE-1" }, { ...source, kind: "allotment", number: "AL-1", product_name: "Linked allotment" },
      { ...source, id: 2, kind: "boe", number: "BOE-OTHER", product_name: "Unrelated item" }];
    let confirmed = false;
    let listingRequests = 0;
    let savedBody: unknown;
    let previewBody: unknown;
    let writeCount = 0;
    await page.route(`${approvals}?*`, (route) => {
      listingRequests++;
      const params = new URL(route.request().url()).searchParams;
      const records = params.get("tab") !== "operational" ? [] : confirmed ? rows.slice(2) : rows;
      return route.fulfill({ json: {
        rows: records, total: records.length, can_apply: true,
        counts: { import: 0, boe: confirmed ? 1 : 2, allotment: confirmed ? 0 : 1 },
      } });
    });
    await page.route("**/api/masters/item-names/?*", (route) => route.fulfill({ json: { results: [planningItem] } }));
    await page.route((url) => url.pathname.endsWith("/approvals/confirm-product/"), (route) => {
      const review = {
        eligible: { boe: 1, allotment: 1 }, conflicts: [], excluded: { boe: 0, allotment: 0 },
        already_confirmed: { boe: 0, allotment: 0 },
      };
      if (route.request().method() === "GET") return route.fulfill({ json: review });
      const body = route.request().postDataJSON();
      if (body.preview) {
        previewBody = body;
        return route.fulfill({ json: review });
      }
      confirmed = true;
      writeCount++;
      savedBody = body;
      return route.fulfill({ json: {
        ...review, affected_ids: { boe: [1], allotment: [1] }, updated: { boe: 1, allotment: 1 },
        removed_pending: { boe: 1, allotment: 1 },
      } });
    });

    await page.goto("/mapping");
    await page.getByRole("tab", { name: "BOE & Allotment (3)" }).click();
    const table = page.getByRole("table", { name: "BOE & Allotment product mapping" });
    await expect(table.getByRole("columnheader")).toHaveText(["", "SOURCE TYPE", "REFERENCE NUMBER", "PRODUCT NAME / ITEM NAME", "PLANNING ITEM NAME"]);
    await expect(table.getByRole("cell", { name: "AL-1", exact: true })).toBeVisible();
    await expect(page.getByRole("combobox", { name: "Status" })).toHaveCount(0);
    const before = listingRequests;
    const boe = table.getByRole("row").filter({ has: page.getByRole("cell", { name: "BOE-1", exact: true }) });
    if (mode === "single") {
      await boe.getByRole("combobox", { name: "Planning Item Name for BOE BOE-1" }).fill("SODA");
      await page.getByRole("option", { name: "SODA ASH" }).click();
      await boe.getByRole("button", { name: "Review matching records" }).click();
      await expect(boe.getByText("Eligible · BOE 1 · Allotment 1 · Total 2")).toBeVisible();
      await boe.getByRole("button", { name: "CONFIRM & UPDATE ALL" }).click();
    } else {
      await boe.getByRole("checkbox", { name: "Select BOE BOE-1" }).check();
      const bulk = page.getByRole("region", { name: "Bulk Planning Item mapping" });
      await bulk.getByRole("combobox", { name: "Bulk Planning Item Name" }).fill("SODA");
      await page.getByRole("option", { name: "SODA ASH" }).click();
      await bulk.getByRole("button", { name: "Review selected documents" }).click();
      await expect(bulk.getByText("Eligible · BOE 1 · Allotment 1 · Total 2")).toBeVisible();
      expect(writeCount).toBe(0);
      await bulk.getByRole("button", { name: "Confirm bulk update" }).click();
    }
    await expect(page.getByText("Planning Item Names updated · BOE 1 · Allotment 1 · Total 2")).toBeVisible();
    await expect(table.getByRole("cell", { name: "BOE-OTHER", exact: true })).toBeVisible();
    await expect(table.getByRole("cell", { name: "AL-1", exact: true })).toHaveCount(0);
    await expect(page.getByRole("tab", { name: "BOE & Allotment (1)" })).toBeVisible();
    expect(writeCount).toBe(1);
    expect(listingRequests).toBe(before);
    if (mode === "single") {
      expect(savedBody).toEqual({ bulk: true, kind: "boe", row_id: 1, document_id: 1,
        identity, planning_item_id: 7, expected_planning_item_id: null });
    } else {
      const body = { bulk: true, documents: [{ kind: "boe", document_id: 1, product_name: "SODA ASH" }], planning_item_id: 7 };
      expect(previewBody).toEqual({ ...body, preview: true });
      expect(savedBody).toEqual(body);
    }
  });
}
