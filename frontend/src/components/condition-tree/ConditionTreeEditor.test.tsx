import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import ConditionTreeEditor, { type TreeGroup } from "./ConditionTreeEditor";

type Leaf = { v: string };
type N = Leaf | { operator: string; conditions: N[] };
const isGroup = (n: N): n is N & TreeGroup<N> => "conditions" in n;

function Harness() {
    const [root, setRoot] = useState<TreeGroup<N>>({ operator: "AND", conditions: [] });
    return <ConditionTreeEditor<N> root={root} onChange={setRoot} isGroup={isGroup} newLeaf={() => ({ v: "" })}
        operators={[{ value: "AND", label: "AND" }, { value: "NOT", label: "NOT" }]}
        logicLabel={() => "logic"} removeGroupLabel="rm group" emptyText="empty"
        renderLeaf={({ index, onRemove }) => <button onClick={onRemove}>leaf {index}</button>} />;
}

describe("ConditionTreeEditor", () => {
    it("adds and removes conditions, nests groups, and limits NOT to one child", () => {
        render(<Harness />);
        expect(screen.getByText("empty")).toBeTruthy();
        fireEvent.click(screen.getByText("Condition"));
        expect(screen.getByText("leaf 0")).toBeTruthy();
        fireEvent.click(screen.getByText("leaf 0"));
        expect(screen.getByText("empty")).toBeTruthy();

        fireEvent.click(screen.getByText("Group"));
        expect(screen.getByText("leaf 0")).toBeTruthy();
        expect(screen.getAllByLabelText("logic")).toHaveLength(2);
        fireEvent.click(screen.getByLabelText("rm group"));
        expect(screen.getAllByLabelText("logic")).toHaveLength(1);

        fireEvent.click(screen.getByText("Condition"));
        fireEvent.change(screen.getByLabelText("logic"), { target: { value: "NOT" } });
        expect(screen.queryByText("Condition")).toBeNull();
    });
});
