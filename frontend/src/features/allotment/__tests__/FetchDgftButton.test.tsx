import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { toast } from "sonner";

import api from "@/api/axios";
import { FetchDgftButton } from "../FetchDgftButton";

vi.mock("@/api/axios", () => ({ default: { post: vi.fn(), get: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), warning: vi.fn(), error: vi.fn() } }));

it("queues a filtered refresh and reports failures after the backend completes", async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { token: "refresh-token" } });
    vi.mocked(api.get).mockResolvedValue({ data: { state: "completed", matching_allotments: 4, duplicates_skipped: 2, total: 3, updated: 2, failed: 1 } });
    const client = new QueryClient();
    const onFinished = vi.fn();
    const scope = { search: "vitality", type: "AT", port: 1 };
    render(<QueryClientProvider client={client}><FetchDgftButton scope={scope} onFinished={onFinished} /></QueryClientProvider>);
    await userEvent.click(screen.getByRole("button", { name: "Fetch from DGFT" }));
    expect(api.post).toHaveBeenCalledWith("allotments/fetch-dgft/", undefined, { params: scope });
    expect(api.get).toHaveBeenCalledWith(
        "allotments/fetch-dgft/",
        expect.objectContaining({ params: { token: "refresh-token" } }),
    );
    await waitFor(() => expect(toast.warning).toHaveBeenCalledWith("DGFT refresh finished. 2 fetched, 1 failed.", { description: "4 matching allotments, 3 unique DFIAs, 2 duplicates skipped." }));
    expect(onFinished).toHaveBeenCalledOnce();
    expect(screen.getByRole("button", { name: "Fetch from DGFT" })).toBeEnabled();
});
