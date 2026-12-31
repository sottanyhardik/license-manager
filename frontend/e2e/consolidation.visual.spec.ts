import { test, type Page } from "@playwright/test";
import fs from "node:fs";
import AxeBuilder from "@axe-core/playwright";

/**
 * Visual pass over the consolidated screens (reports hub, header menus, drawers, licence overview).
 * Mocked API with small invented data: nothing here touches a real backend or real records.
 * Output: docs/ui-ux/screenshots/consolidation/*.png and notes.json (console errors, unmocked URLs).
 */
// THEME=dark npx playwright test ... captures dark mode (files get a -dark suffix and a colour-contrast axe check is added).
const THEME = process.env.THEME === "dark" ? "dark" : "light";
const SUFFIX = THEME === "dark" ? "-dark" : "";
const OUT = "../docs/ui-ux/screenshots/consolidation";

const user = {
  id: 1, username: "visual.operator", first_name: "Visual", last_name: "Operator", is_superuser: true,
  roles: ["LICENSE_MANAGER", "ALLOTMENT_MANAGER", "BOE_MANAGER", "TRADE_MANAGER", "USER_MANAGER", "REPORT_VIEWER"],
};

const listMeta = (extra: Record<string, unknown> = {}) => ({
  results: [], count: 0, list_display: ["name"], form_fields: ["name"],
  search_fields: ["name"], filter_fields: [], filter_config: {}, ordering_fields: [], nested_field_defs: {}, nested_list_display: {},
  field_meta: { name: { type: "string", label: "Name", required: true } }, default_filters: {}, inline_editable: [], current_page: 1, total_pages: 1, page_size: 25, has_next: false, has_previous: false,
  ...extra,
});

const importItems = [{
  id: 11, serial_number: 1, description: "Plastic film", hs_code: "3920", unit: "KGS", quantity: "1000", cif_fc: "5000", balance_cif_fc: "3200",
  condition_type: "5%", items: [1, 2], items_detail: [{ id: 1, name: "BOPP FILM" }, { id: 2, name: "ALUMINIUM FOIL" }],
}, {
  id: 12, serial_number: 2, description: "Packing material", hs_code: "4819", unit: "KGS", quantity: "400", cif_fc: "1200", balance_cif_fc: "1200",
  condition_type: "", items: [], items_detail: [],
}];

const licenseRecord = {
  id: 5, license_number: "0311000001", exporter_name: "Sun Exports Pvt Ltd", latest_transfer: "Transferred to Acme Foods on 2026-02-01",
  balance_cif: "4400", condition_sheet: "Only for packaging of dairy products.", balance_report_notes: "", get_norm_class: "E1",
  export_license: [{ id: 7, description: "Processed cheese", cif_fc: "6200", fob_fc: "6000" }], import_license: importItems, license_documents: [],
};

const trade = (id: number, direction: string, inv: string, counterpart?: { id: number; type: string }) => ({
  id, direction, direction_label: direction === "SALE" ? "Sale" : "Purchase", invoice_number: inv, invoice_date: "2026-08-01",
  license_type_label: "DFIA", from_company_label: direction === "SALE" ? "Us Ltd" : "Sun Exports", to_company_label: direction === "SALE" ? "Acme Foods" : "Us Ltd",
  total_amount: "250000", paid_or_received: "100000", due_amount: "150000", counterpart_info: counterpart ?? null,
  boes: [{ bill_of_entry_number: "BOE-7001" }],
  lines: [{ id: 1, sr_number_label: "1", description: "Plastic film", hsn_code: "3920", qty_kg: "1000", cif_fc: "5000", cif_inr: "410000", amount_inr: "250000" }],
});

function body(pathname: string, search: URLSearchParams): unknown {
  const p = pathname.replace(/^\/api\//, "");
  if (p.endsWith("auth/me/")) return user;
  if (p === "masters/companies/") return listMeta({ results: [{ id: 1, name: "Acme Foods" }, { id: 2, name: "Sun Exports Pvt Ltd" }], count: 2 });
  if (p === "auth/users/") return { count: 2, results: [
    { id: 1, username: "visual.operator", email: "op@example.com", first_name: "Visual", last_name: "Operator", is_active: true, is_superuser: true, roles: ["LICENSE_MANAGER"] },
    { id: 2, username: "viewer.one", email: "v@example.com", first_name: "", last_name: "", is_active: true, is_superuser: false, roles: ["LICENSE_VIEWER"] },
  ] };
  if (p === "auth/users/2/") return { id: 2, username: "viewer.one", email: "v@example.com", first_name: "Vera", last_name: "Iyer", is_active: true, is_staff: false, is_superuser: false, roles: ["LICENSE_VIEWER"] };
  if (p.startsWith("auth/users/available-roles")) return ["LICENSE_MANAGER", "LICENSE_VIEWER", "ALLOTMENT_MANAGER", "TRADE_MANAGER", "USER_MANAGER"];
  if (p === "licenses/5/") return licenseRecord;
  if (p === "licenses/5/balance-ledger/") return { financial_ledger: { rows: [], summary: { has_trading_activity: false, missing_purchase_warning: { show_warning: false, message: "" } } }, customs_ledger: { rows: [], summary: {} }, reconciliation: {} };
  if (p === "licenses/5/overview-summary/") return { license_number: "0311000001", authorisation_number: null, file_number: "F-221", license_date: "2025-01-10", license_expiry_date: "2027-01-09", importer: "Us Ltd", status: "Active", purchase_status_id: 1, purchase_status_code: "GE", purchase_status_label: "Goods Expected", port_code: "INNSA", port_name: "Nhava Sheva", summary: { total_boes: 3, total_allotments: 2, total_planned_cif: 0, total_cif: 6200, total_debited_cif: 1800, total_allotted_cif: 0, total_balance_cif: 4400 } };
  if (p === "licenses/5/overview-items/") return { rows: importItems.map((i, n) => ({ id: i.id, description: i.description, hs_code: i.hs_code, unit: i.unit, total_qty: 1000 - n * 600, total_cif: 5000 - n * 3800, debited_qty: 300, debited_cif: 1500, allotted_qty: 0, allotted_cif: 0, balance_qty: 700 - n * 600, balance_cif: 3500 - n * 2300 })) };
  if (p === "licenses/5/item-usage/") return { boes: [{ id: 1, bill_of_entry_number: "BOE-7001", date: "2026-03-02", port: "INNSA", company: "Acme Foods", quantity: "300", cif_fc: "1500", cif_inr: "123000" }], allotments: [] };
  if (p === "masters/item-names/") return { results: [{ id: 3, name: "CHEESE" }] };
  if (p === "trades/") return listMeta({ results: [trade(21, "SALE", "SL-0021", { id: 22, type: "purchase" }), trade(23, "SALE", "SL-0023")], count: 2 });
  if (p === "trades/22/") return trade(22, "PURCHASE", "PU-0022", { id: 21, type: "sale" });
  if (p === "allotments/") return listMeta({ results: [], count: 0 });
  if (p.startsWith("license-ledger/license-wise")) return { results: [], count: 0 };
  if (p.startsWith("license-ledger/summary")) return {};
  if (/license-ledger\/12\/ledger_detail/.test(p)) return null;
  return { results: [], count: 0 };
}

async function setup(page: Page, notes: Record<string, unknown>) {
  const errors: string[] = [];
  const unmocked = new Set<string>();
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => { if (m.type() === "error" && !m.text().includes("favicon")) errors.push(m.text().slice(0, 200)); });
  await page.addInitScript((u) => {
    localStorage.setItem("access", "t"); localStorage.setItem("refresh", "t"); localStorage.setItem("user", JSON.stringify(u));
  }, user);
  await page.addInitScript((t) => localStorage.setItem("theme", t), THEME);
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    const data = body(url.pathname, url.searchParams);
    if (method !== "GET") { await route.fulfill({ status: 200, contentType: "application/json", body: "{}" }); return; }
    if (data === null) { unmocked.add(url.pathname); await route.fulfill({ status: 404, contentType: "application/json", body: "{}" }); return; }
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(data) });
  });
  return { errors, unmocked, flush: (name: string) => { notes[name] = { errors: [...new Set(errors)], unmocked: [...unmocked] }; } };
}

const shots: Array<{ name: string; path: string; prep?: (page: Page) => Promise<void>; only?: string }> = [
  { name: "reports-hub", path: "/reports" },
  { name: "header-operations-menu", path: "/dashboard", only: "1440", prep: async (p) => { await p.getByRole("button", { name: /^operations$/i }).click(); } },
  { name: "header-reports-menu", path: "/dashboard", only: "1440", prep: async (p) => { await p.getByRole("button", { name: /^reports$/i }).first().click(); } },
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
        const ctx = await setup(page, notes);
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
