import { useState } from "react";
import type { RuleGroup } from "@/api/planningRuleApi";
import { Button } from "@/components/ui/button";
import { hasIncompleteCondition, readSavedRules, reportRuleFields, reportRuleOperators, storageKey } from "./ruleState";
import { ExpressionTreeEditor } from "@/pages/planning/ExpressionTreeEditor";

interface Props {
    rule: RuleGroup;
    onChange: (rule: RuleGroup) => void;
    onApply: (rule: RuleGroup | null) => void;
    applied: boolean;
    previewing: boolean;
    previewPending: boolean;
    matchingCount?: number;
    requestError: string;
}

export function ItemReportRules({ rule, onChange, onApply, applied, previewing, previewPending, matchingCount, requestError }: Props) {
    const [saved, setSaved] = useState(readSavedRules);
    const [name, setName] = useState("");
    const [error, setError] = useState("");
    const incomplete = hasIncompleteCondition(rule);
    const save = () => {
        const next = { ...saved, [name.trim()]: rule };
        try {
            localStorage.setItem(storageKey, JSON.stringify(next));
            setSaved(next);
            setError("");
        } catch {
            setError("Unable to save the rule in this browser.");
        }
    };

    return <details className="mx-4 my-2 rounded-md border p-3">
        <summary className="cursor-pointer text-sm font-medium">Advanced rules{previewing ? " (preview)" : applied ? " (applied)" : ""}</summary>
        <div className="mt-3 space-y-3">
            <ExpressionTreeEditor group={rule} onChange={onChange} fields={reportRuleFields}
                                  operatorsForField={field => reportRuleOperators.get(field) ?? []} />
            <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" disabled={incomplete || Boolean(requestError)} onClick={() => onApply(rule)}>Apply rule</Button>
                {(applied || rule.conditions.length > 0) && <Button size="sm" variant="outline" onClick={() => onApply(null)}>Clear rules</Button>}
                <input aria-label="Rule set name" value={name} onChange={event => setName(event.target.value)}
                       placeholder="Rule set name" className="rounded-md border px-2 py-1 text-sm" />
                <Button size="sm" variant="outline" disabled={!name.trim() || incomplete || previewPending || Boolean(requestError)} onClick={save}>Save rule set</Button>
                <select aria-label="Load saved rule set" value="" className="rounded-md border bg-background px-2 py-1 text-sm"
                        onChange={event => { onChange(saved[event.target.value]); setName(event.target.value); }}>
                    <option value="" disabled>Load saved rule set</option>
                    {Object.keys(saved).sort().map(key => <option key={key} value={key}>{key}</option>)}
                </select>
            </div>
            {(applied || previewing) && <p role="status">
                {previewPending ? "Updating preview…" : matchingCount !== undefined ? `${matchingCount} matching import items` : ""}
            </p>}
            {incomplete && <p className="text-sm text-muted-foreground">Enter a value for each condition.</p>}
            {(error || requestError) && <p role="alert">{error || requestError}</p>}
        </div>
    </details>;
}
