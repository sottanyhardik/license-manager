import { ALLOTMENT_ROLES, BOE_ROLES, INCENTIVE_LICENSE_ROLES, LEDGER_ROLES, LICENSE_ROLES, REPORT_ROLES, TRADE_ROLES, USER_ADMIN_ROLES } from "./authorizationRoles";

// Master data is readable by anyone who holds a module role; the API decides per entity. A user with no role at all
// used to open /masters/* and land on a page of "Access denied" toasts, so route them to /403 instead.
export const MASTER_READ_ROLES = Array.from(new Set([
  ...LICENSE_ROLES, ...ALLOTMENT_ROLES, ...BOE_ROLES, ...TRADE_ROLES, ...INCENTIVE_LICENSE_ROLES, ...LEDGER_ROLES, ...REPORT_ROLES, ...USER_ADMIN_ROLES,
]));
