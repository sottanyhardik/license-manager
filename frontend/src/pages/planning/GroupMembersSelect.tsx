import { useEffect, useRef, useState } from "react";
import AsyncSelect from "react-select/async";

import api from "@/api/axios";
import type { RuleGroup } from "@/api/planningRuleApi";
import { saveMemberLinkRule } from "@/api/planningRuleApi";

import { ExpressionTreeEditor } from "./ExpressionTreeEditor";
import { emptyRuleCondition } from "./expressionTreeUtils";

type Option = { value: number; label: string };

interface Props {
  value: number[];
  names?: string[];
  onChange: (ids: number[], names: string[]) => void;
  excludeIds?: number[];
  disabled?: boolean;
  ariaLabel?: string;
  /** Per-member match tree; a member without one is always linked with the group. */
  conditions?: Record<string, RuleGroup>;
  onConditions?: (next: Record<string, RuleGroup>) => void;
  /** Saves each member's Link rule on its own as it is entered (once complete); members saved on the rule only. */
  autosave?: { sion: number; parent: number };
}

/** A tree is complete when every condition has a value and no group is empty. */
const isComplete = (node: RuleGroup | { value?: string }): boolean =>
  "conditions" in node ? node.conditions.length > 0 && node.conditions.every(isComplete) : String(node.value ?? "").trim() !== "";

type SaveState = "saving" | "saved" | string;


async function searchItemNames(search: string): Promise<Option[]> {
  const { data } = await api.get("masters/item-names/", { params: { search, is_active: true, page_size: 25 } });
  return ((data?.results ?? data ?? []) as { id: number; name: string }[]).map((item) => ({ value: item.id, label: item.name }));
}

/** Extra items that form one shared pool with the row's item (their usage counts against the row). */
export function GroupMembersSelect({ value, names = [], onChange, excludeIds = [], disabled = false, ariaLabel = "Group members", conditions = {}, onConditions, autosave }: Props) {
  const selected: Option[] = value.map((id, i) => ({ value: id, label: names[i] ?? String(id) }));
  const [status, setStatus] = useState<Record<string, SaveState>>({});
  const lastSaved = useRef<Record<string, string>>({});
  const seen = useRef(false);
  const serialized = JSON.stringify(conditions);
  useEffect(() => {
    if (!autosave || disabled) return;
    if (!seen.current) {  // the rule as loaded is already saved
      seen.current = true;
      lastSaved.current = Object.fromEntries(Object.entries(conditions).map(([k, v]) => [k, JSON.stringify(v)]));
      return;
    }
    const timer = setTimeout(() => {
      for (const m of value) {
        const key = String(m);
        const tree = conditions[key];
        const text = tree ? JSON.stringify(tree) : "";
        if ((lastSaved.current[key] ?? "") === text || (tree && !isComplete(tree))) continue;
        setStatus((prev) => ({ ...prev, [key]: "saving" }));
        saveMemberLinkRule(autosave.sion, autosave.parent, m, tree ?? null)
          .then(() => { lastSaved.current[key] = text; setStatus((prev) => ({ ...prev, [key]: "saved" })); })
          .catch((e) => setStatus((prev) => ({ ...prev, [key]: e?.response?.data?.detail || "Not saved; use Save Changes" })));
      }
    }, 800);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [serialized, autosave?.sion, autosave?.parent, disabled]);
  return (
    <div>
      <label className="text-xs text-muted-foreground">Group members (optional)</label>
      <AsyncSelect<Option, true>
        isMulti
        isDisabled={disabled}
        aria-label={ariaLabel}
        cacheOptions
        defaultOptions
        value={selected}
        loadOptions={async (input) => (await searchItemNames(input)).filter((o) => !excludeIds.includes(o.value))}
        onChange={(options) => onChange(options.map((o) => o.value), options.map((o) => o.label))}
        placeholder="Add items that share this row's pool..."
        noOptionsMessage={() => "No matching items"}
      />
      {onConditions && selected.map((m) => {
        const key = String(m.value);
        const tree = conditions[key];
        return (
          <div key={m.value} className="mt-2 rounded-md border border-border/70 p-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium">{`Link rule · ${m.label}`}</span>
              {tree
                ? <button type="button" disabled={disabled} className="text-muted-foreground underline"
                    onClick={() => { const { [key]: _drop, ...rest } = conditions; onConditions(rest); }}>Always add</button>
                : <button type="button" disabled={disabled} className="text-primary underline"
                    onClick={() => onConditions({ ...conditions, [key]: { operator: "OR", conditions: [emptyRuleCondition()] } })}>Add only when it matches…</button>}
            </div>
            {tree
              ? <div className="mt-2"><ExpressionTreeEditor group={tree} onChange={(next) => onConditions({ ...conditions, [key]: next })} /></div>
              : <p className="text-[10px] text-muted-foreground">Added to every line this rule matches.</p>}
            {autosave && status[key] && <p role="status" className="mt-1 text-[10px] text-muted-foreground">{status[key] === "saving" ? "Saving…" : status[key] === "saved" ? "Saved" : status[key]}</p>}
          </div>
        );
      })}
      <p className="mt-1 text-[10px] text-muted-foreground">
        Selected items and this row's item plan as one group: their combined usage counts against this row's percentage.
      </p>
    </div>
  );
}
