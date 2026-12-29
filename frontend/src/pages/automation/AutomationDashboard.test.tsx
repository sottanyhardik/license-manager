import { render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";
import api from "@/api/axios";
import AutomationDashboard from "./AutomationDashboard";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn() } }));

const totals = { PENDING: 2, RUNNING: 1, NEEDS_HUMAN: 1, PAUSED: 0, SUCCEEDED: 5, FAILED: 1, DEAD: 2, CANCELLED: 0 };
const dashboard = {
    generated_at: "2026-12-29T10:00:00Z", last_success_at: "2026-12-29T09:00:00Z", totals,
    by_type: [{ job_type: "portal_fetch", total: 9, pending: 2, running: 1, needs_human: 1, failed: 1, dead: 2, succeeded: 5, last_success_at: "2026-12-29T09:00:00Z" }],
    needs_human: [{ id: 1, job_type: "portal_fetch", key: "lic-1", reason: "CAPTCHA", prompt: "Solve the captcha", waiting_since: "2026-12-29T08:00:00Z" }],
    recent_failures: [{ id: 2, job_type: "portal_fetch", key: "lic-2", status: "DEAD", attempts: 5, max_attempts: 5, last_error: "login failed password=[REDACTED]", updated_on: "2026-12-29T07:00:00Z" }],
};
const counts = { import: { records: 10, descriptions: 4 }, boe: { records: 3, descriptions: 2 }, allotment: { records: 1, descriptions: 1 } };

function setup(overrides: { dashboard?: unknown; countsFail?: boolean } = {}) {
    vi.mocked(api.get).mockImplementation(async (path: string) => {
        if (path === "automation/dashboard/") return { data: overrides.dashboard ?? dashboard };
        if (overrides.countsFail) throw new Error("boom");
        return { data: counts };
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(<QueryClientProvider client={client}><MemoryRouter><AutomationDashboard /></MemoryRouter></QueryClientProvider>);
}

beforeEach(() => vi.clearAllMocks());

it("shows job totals, the person-needed list and recent failures", async () => {
    setup();
    const totalsSection = await screen.findByRole("region", { name: "Job totals" });
    expect(within(totalsSection).getByText("Pending").nextSibling?.textContent).toContain("2");
    expect(within(totalsSection).getByText("Failed / dead-lettered").nextSibling?.textContent).toContain("3");
    const human = screen.getByRole("region", { name: "Needs a person" });
    expect(within(human).getByText("CAPTCHA")).toBeInTheDocument();
    expect(within(human).getByText(/Solve the captcha/)).toBeInTheDocument();
    const failures = screen.getByRole("region", { name: "Recent failures" });
    expect(within(failures).getByText("Dead-lettered")).toBeInTheDocument();
    expect(within(failures).getByText(/password=\[REDACTED\]/)).toBeInTheDocument();
});

it("adds up the mapping queues that still need a decision", async () => {
    setup();
    const section = await screen.findByRole("region", { name: "Verification required" });
    expect(await within(section).findByText("7")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "Open mapping" })).toHaveAttribute("href", "/mapping");
});

it("shows empty states when nothing has run yet", async () => {
    setup({ dashboard: { ...dashboard, totals: Object.fromEntries(Object.keys(totals).map((k) => [k, 0])), by_type: [], needs_human: [], recent_failures: [], last_success_at: null } });
    expect(await screen.findByText("No automation jobs yet")).toBeInTheDocument();
    expect(screen.getByText("No failed or dead-lettered jobs")).toBeInTheDocument();
    expect(screen.getByText(/Nothing is waiting for a CAPTCHA/)).toBeInTheDocument();
});

it("says so when the mapping counts are unavailable instead of inventing a number", async () => {
    setup({ countsFail: true });
    expect(await screen.findByText("Mapping counts are unavailable.")).toBeInTheDocument();
});

it("states that browser health is not available", async () => {
    setup();
    expect(await screen.findByText(/Browser \/ worker health: not available yet/)).toBeInTheDocument();
});
