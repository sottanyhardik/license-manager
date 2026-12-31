import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ConfirmDialog from "./ConfirmDialog";

function setup() {
  const onConfirm = vi.fn(), onCancel = vi.fn();
  render(<ConfirmDialog show title="Delete task" message="Delete this task?" severity="danger" confirmText="Delete" onConfirm={onConfirm} onCancel={onCancel} />);
  return { onConfirm, onCancel };
}

describe("ConfirmDialog (Radix)", () => {
  it("is an alertdialog named by its title, with focus on the confirm button", async () => {
    setup();
    expect(await screen.findByRole("alertdialog", { name: "Delete task" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toHaveFocus();
  });
  it("Escape cancels, Enter confirms", async () => {
    const { onConfirm, onCancel } = setup();
    await screen.findByRole("alertdialog");
    await userEvent.keyboard("{Enter}"); // focus is on the confirm button
    expect(onConfirm).toHaveBeenCalledTimes(1);
    await userEvent.keyboard("{Escape}");
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
  it("Enter on the Cancel button cancels instead of confirming", async () => {
    const { onConfirm, onCancel } = setup();
    await screen.findByRole("alertdialog");
    screen.getByRole("button", { name: "Cancel" }).focus();
    await userEvent.keyboard("{Enter}");
    expect(onConfirm).not.toHaveBeenCalled();
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
  it("renders nothing when show is false", () => {
    render(<ConfirmDialog show={false} onConfirm={() => {}} onCancel={() => {}} />);
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });
});
