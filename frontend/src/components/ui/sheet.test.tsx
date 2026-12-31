import { useState } from "react";
import { describe, expect, it } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "./sheet";

function Harness() {
    const [open, setOpen] = useState(false);
    return (
        <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger>Edit record</SheetTrigger>
            <SheetContent>
                <SheetTitle>Edit allotment</SheetTitle>
                <SheetDescription>Change quantities</SheetDescription>
                <input aria-label="Quantity" />
            </SheetContent>
        </Sheet>
    );
}

describe("Sheet", () => {
    it("opens as a named dialog, closes on Escape and returns focus to the trigger", async () => {
        const user = userEvent.setup();
        render(<Harness />);
        const trigger = screen.getByRole("button", { name: "Edit record" });

        await user.click(trigger);
        expect(screen.getByRole("dialog", { name: "Edit allotment" })).toBeInTheDocument();

        await user.keyboard("{Escape}");
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(trigger).toHaveFocus();
    });

    it("closes from the close button", async () => {
        const user = userEvent.setup();
        render(<Harness />);
        await user.click(screen.getByRole("button", { name: "Edit record" }));
        await user.click(screen.getByRole("button", { name: "Close" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    });
});
