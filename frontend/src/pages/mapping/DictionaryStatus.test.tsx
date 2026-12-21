import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import api from "@/api/axios";
import DictionaryStatus from "./DictionaryStatus";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn() } }));

const wrap = () => render(
    <QueryClientProvider client={new QueryClient()}><DictionaryStatus /></QueryClientProvider>,
);

describe("DictionaryStatus", () => {
    it("shows the registry counts in development", async () => {
        vi.mocked(api.get).mockResolvedValue({ data: { confirmed_mappings: 5040, manual_applied: 1, auto_reused: 2, conflicts: 3, unmatched_records: 4, unmatched_descriptions: 4 } });
        wrap();
        expect(await screen.findByText("5,040")).toBeInTheDocument();
    });

    it("renders nothing when the endpoint is blocked (production 404)", async () => {
        vi.mocked(api.get).mockRejectedValue({ response: { status: 404 } });
        wrap();
        await new Promise((r) => setTimeout(r, 50));
        expect(screen.queryByRole("status", { name: "Runtime dictionary" })).toBeNull();
    });
});
