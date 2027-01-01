import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import DebouncedAsyncSelect from "./DebouncedAsyncSelect";

vi.mock("../api/axios", () => ({
    default: { get: vi.fn((url: string) => Promise.resolve({ data: { id: Number(url.split("/").filter(Boolean).pop()), name: `Name ${url.split("/").filter(Boolean).pop()}` } })) },
}));

describe("DebouncedAsyncSelect maxVisibleChips", () => {
    it("shows the first chips and a +N summary so the control keeps one row", async () => {
        render(<DebouncedAsyncSelect endpoint="/statuses/" value="1,2,3,4" onChange={() => {}} isMulti maxVisibleChips={1} ariaLabel="Purchase Status" />);
        expect(await screen.findByText("+3 more")).toBeInTheDocument();
        expect(screen.getAllByText(/^Name \d$/)).toHaveLength(1);
    });

    it("renders every chip when the prop is not set", async () => {
        render(<DebouncedAsyncSelect endpoint="/statuses/" value="1,2,3" onChange={() => {}} isMulti ariaLabel="Purchase Status" />);
        expect(await screen.findByText("Name 3")).toBeInTheDocument();
        expect(screen.getAllByText(/^Name \d$/)).toHaveLength(3);
    });
});
