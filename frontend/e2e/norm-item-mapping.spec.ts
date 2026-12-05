import {expect, test} from "@playwright/test";

test("confirm an explicit SION parent and open its Planning products", async ({page}) => {
  const user = {id: 1, username: "norm.qa", is_superuser: true, roles: ["LICENSE_MANAGER", "LICENSE_VIEWER"]};
  await page.addInitScript(actor => {
    localStorage.setItem("access", "norm-fixture-access");
    localStorage.setItem("refresh", "norm-fixture-refresh");
    localStorage.setItem("user", JSON.stringify(actor));
  }, user);
  let confirmed = false;
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    if (path.endsWith("/auth/me/")) return route.fulfill({json: user});
    if (path.endsWith("/overview-summary/")) {
      return route.fulfill({json: {license_number: "NORM-QA", balance_cif: "300", summary: {}}});
    }
    if (path.endsWith("/balance-ledger/")) {
      return route.fulfill({json: {financial_ledger: {summary: {has_trading_activity: false}}}});
    }
    if (path.endsWith("/licenses/")) {
      return route.fulfill({json: {
        results: [{
          id: 2509, license_number: "NORM-QA", license_date: "01-01-2026", license_expiry_date: "31-12-2026",
          ledger_date: null, port_name: "INNSA1", exporter_name: "Norm Exporter", exporter_iec: "0300000000",
          get_norm_class: "E126", get_balance_cif: "300", latest_transfer: null,
          purchase_status_label: "DFIA", purchase_status_code: "DFIA", is_manually_planned: false,
          has_tl: false, has_copy: false, has_condition_sheet: false,
        }],
        count: 1, current_page: 1, total_pages: 1, page_size: 25, has_next: false, has_previous: false,
        list_display: [], form_fields: [], search_fields: [], filter_fields: [], filter_config: {},
        ordering_fields: [], nested_field_defs: {}, nested_list_display: {}, field_meta: {}, default_filters: {}, inline_editable: [],
      }});
    }
    if (path.endsWith("/norm-item-mapping/")) {
      if (route.request().method() === "POST") {
        expect(route.request().postDataJSON()).toEqual({
          norm: 126,
          changes: [{id: 71, parent_id: 81, revision: 0}],
        });
        confirmed = true;
      }
      const norm = confirmed || url.searchParams.has("norm") ? 126 : null;
      return route.fulfill({json: {
        norms: [{id: 126, norm_class: "E126"}, {id: 132, norm_class: "E132"}],
        norm_id: norm,
        parents: norm ? [{id: 81, item_name_id: 91, name: "Relevant Fats and Oils",
                           children: [{id: 101, name: "Palm Kernel Oil"}]}] : [],
        rows: [{id: 71, serial_number: 2, description: "Relevant oils", hsn: "15119020",
                existing_item_ids: confirmed ? [91] : [], existing_item_names: confirmed ? ["Relevant Fats and Oils"] : [],
                confirmed_norm_parent_id: confirmed ? 81 : null, suggested_parent_id: null,
                revision: confirmed ? 1 : 0, status: confirmed ? "confirmed" : "pending", reason: "Review licence source"}],
      }});
    }
    if (path.endsWith("/licenses/2509/")) {
      return route.fulfill({json: {import_license: [], export_license: [],
        plan_utilization: confirmed ? [{
          group_id: 71, member_ids: [71], serials: [2], description: "Relevant oils", available_quantity: 100,
          total_quantity: 100, configured_item_groups: [{
            import_item_id: 71, parent_item_name_id: 91, parent_name: "Relevant Fats and Oils",
            norm_parent_id: 81, norm_code: "E126", serial_number: 2,
            entitlement_quantity: "100", entitlement_cif: "200",
            children: [{id: 99, name: "Palm Kernel Oil", child_membership_id: 101}],
          }],
        }] : [],
      }});
    }
    return route.fulfill({json: {results: [], count: 0}});
  });

  await page.goto("/licenses/2509/overview?tab=items");
  const workspace = page.getByRole("region", {name: "License NORM-QA details"});
  await expect(workspace.getByRole("tab", {name: "Import Items"})).toHaveAttribute("aria-selected", "true");
  await workspace.getByRole("button", {name: "SION and product mapping"}).click();
  await expect(page.getByLabel("Applicable SION")).toHaveValue("");
  await page.getByLabel("Applicable SION").selectOption("126");
  await page.getByLabel("Parent for import item 2").selectOption("81");
  await expect(page.getByText("Palm Kernel Oil")).toBeVisible();
  await page.getByRole("button", {name: "Confirm selected mappings (1)"}).click();
  await expect(page.getByText("Norm mappings saved")).toBeVisible();
  await page.getByRole("tab", {name: "Planning", exact: true}).click();
  await page.getByRole("button", {name: "Edit planning for Relevant oils"}).click();
  await expect(page.getByText("Palm Kernel Oil", {exact: true}).first()).toBeVisible();
});

test("Item Pivot shows the confirmed norm's child and keeps the other norm separate", async ({page}) => {
  const user = {id: 1, username: "norm.pivot.qa", is_superuser: true, roles: ["LICENSE_MANAGER", "LICENSE_VIEWER"]};
  await page.addInitScript(actor => {
    localStorage.setItem("access", "norm-pivot-fixture-access");
    localStorage.setItem("refresh", "norm-pivot-fixture-refresh");
    localStorage.setItem("user", JSON.stringify(actor));
  }, user);
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/auth/me/")) return route.fulfill({json: user});
    if (path.endsWith("/item-pivot/available-norms/")) return route.fulfill({json: [
      {norm_class: "E126", description: "Oil products"}, {norm_class: "E132", description: "Vegetable oil"},
    ]});
    if (path.endsWith("/item-pivot/")) {
      const groups = [
        ["E126", "Relevant Fats and Oils", 71, "30"],
        ["E132", "Vegetable Oil", 72, "20"],
      ].map(([norm, parent_name, import_item_id, planned]) => ({
        norm, parent_name, import_item_id, serial_number: import_item_id, unit: "KG", hsn: "15119020",
        entitlement_qty: "100", entitlement_cif: "200", child_planned_qty: planned,
        legacy_planned_qty: "0", boe_qty: "0", boe_cif: "0", allotted_qty: "0", allotted_cif: "0",
        remaining_qty: "100", available_item_cif: "200", unallocated_qty: "70",
        mapping_status: "confirmed", reconciliation_status: "reconciled", unattributed_transactions: [],
        children: [{
          item_name_id: 99, child_membership_id: import_item_id, name: "Palm Kernel Oil", is_active: true,
          planned_qty: planned, allotted_qty: "0", boe_qty: "0", boe_cif: "0", remaining_planned_qty: planned,
          unplanned_debit: false, transactions: [],
        }],
      }));
      return route.fulfill({json: {
        groups: [{
          notification_number: "NORM-QA", purchase_status: {id: 1, name: "Current"}, license_count: 1,
          item_groups: [], totals: {items: {}},
          licenses: [{license_id: 2509, license_number: "NORM-PIVOT-QA", items: {}, item_name_groups: groups}],
        }],
      }});
    }
    return route.fulfill({json: {results: [], count: 0}});
  });

  await page.goto("/reports/item-pivot");
  await page.getByRole("button", {name: "E126 Oil products", exact: true}).click();
  await page.getByRole("button", {name: /Notification NORM-QA/}).click();
  await page.getByText(/E126 · Relevant Fats and Oils · NORM-PIVOT-QA/).click();
  await expect(page.getByRole("rowheader", {name: "Palm Kernel Oil"})).toBeVisible();
  await expect(page.getByText(/E132 · Vegetable Oil · NORM-PIVOT-QA/)).toHaveCount(0);
});
