import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { Table, TableBody, TableCell, TableHead, TableHeader, TableMessageRow, TableRow } from "./table";

describe("Table", () => {
    it("exposes a named, focusable region with column-scoped headers", () => {
        render(
            <Table label="Licences">
                <TableHeader>
                    <TableRow>
                        <TableHead>Number</TableHead>
                        <TableHead numeric>Balance</TableHead>
                    </TableRow>
                </TableHeader>
                <TableBody>
                    <TableRow>
                        <TableCell>0310001</TableCell>
                        <TableCell numeric>1,250.500</TableCell>
                    </TableRow>
                </TableBody>
            </Table>
        );
        const region = screen.getByRole("region", { name: "Licences" });
        expect(region).toHaveAttribute("tabindex", "0");
        expect(screen.getByRole("table", { name: "Licences" })).toBeInTheDocument();
        expect(screen.getByRole("columnheader", { name: "Number" })).toHaveAttribute("scope", "col");
        expect(screen.getByRole("columnheader", { name: "Balance" })).toHaveClass("text-right");
        expect(screen.getByRole("cell", { name: "1,250.500" })).toHaveClass("text-right", "tabular-nums");
    });

    it("spans the full width for empty and error messages", () => {
        render(
            <Table label="Trades">
                <TableBody>
                    <TableMessageRow colSpan={4} role="alert">Could not load trades</TableMessageRow>
                </TableBody>
            </Table>
        );
        expect(screen.getByRole("alert")).toHaveAttribute("colspan", "4");
    });

    it("bounds the scroll area when maxHeight is set", () => {
        render(<Table label="Rows" maxHeight="70vh"><TableBody /></Table>);
        expect(screen.getByRole("region", { name: "Rows" })).toHaveStyle({ maxHeight: "70vh" });
    });

    it("is not a focusable region when nested (focusable=false)", () => {
        render(<Table label="Nested" focusable={false}><TableBody /></Table>);
        expect(screen.queryByRole("region", { name: "Nested" })).toBeNull();
    });
});
