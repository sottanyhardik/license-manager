import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ErrorBoundary from "./ErrorBoundary";

function Boom({ explode }: { explode: boolean }) {
    if (explode) throw new Error("page crashed");
    return <p>page ok</p>;
}

describe("ErrorBoundary", () => {
    it("clears the error when resetKey changes (navigation to another route)", () => {
        vi.spyOn(console, "error").mockImplementation(() => {});
        const { rerender } = render(<ErrorBoundary resetKey="/a"><Boom explode /></ErrorBoundary>);
        expect(screen.getByRole("alert")).toBeTruthy();

        rerender(<ErrorBoundary resetKey="/b"><Boom explode={false} /></ErrorBoundary>);
        expect(screen.getByText("page ok")).toBeTruthy();
    });

    it("stays in the error state while resetKey is unchanged", () => {
        vi.spyOn(console, "error").mockImplementation(() => {});
        const { rerender } = render(<ErrorBoundary resetKey="/a"><Boom explode /></ErrorBoundary>);
        rerender(<ErrorBoundary resetKey="/a"><Boom explode={false} /></ErrorBoundary>);
        expect(screen.getByRole("alert")).toBeTruthy();
    });

    it("Try again re-renders the children", () => {
        vi.spyOn(console, "error").mockImplementation(() => {});
        let explode = true;
        const Flaky = () => <Boom explode={explode} />;
        render(<ErrorBoundary><Flaky /></ErrorBoundary>);
        explode = false;
        fireEvent.click(screen.getByText("Try again"));
        expect(screen.getByText("page ok")).toBeTruthy();
    });
});
