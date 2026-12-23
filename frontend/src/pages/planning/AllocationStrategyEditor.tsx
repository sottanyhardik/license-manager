import { useEffect, useState } from "react";
import { GroupMembersSelect } from "./GroupMembersSelect";
import { PlanningStrategy, UnitValueRow, PercentageRow, SionItemGroup, fetchSionItemGroups } from "@/services/api/planningRuleApi";
import type { RuleGroup } from "@/api/planningRuleApi";
import { SionImportItemAsyncSelect } from "./SionAsyncItemSelect";

interface Props {
  sionId?: number;
  value: any;
  onChange: (value: any) => void;
  disabled?: boolean;
  errors?: Record<string, string>;
  ruleId?: number;
  planningQuantity?: string;
  onStandardItemSelected?: (name: string) => void;
}

export function AllocationStrategyEditor({
  sionId,
  value = {},
  onChange,
  disabled = false,
  errors = {},
  onStandardItemSelected,
}: Props) {
  const strategy = value.strategy || "STANDARD";
  // UI-only mode: the three group modes are all STANDARD rules whose item carries group members.
  const [groupMode, setGroupMode] = useState<GroupMode | null>(null);
  const mode: StrategyMode = strategy !== "STANDARD" ? strategy : groupMode ?? "STANDARD";
  const handleModeChange = (next: StrategyMode) => {
    if (next === "ITEM_GROUP" || next === "EXISTING_GROUP" || next === "CUSTOM_GROUP" || next === "STANDARD") {
      setGroupMode(next === "STANDARD" ? null : next);
      if (strategy === "STANDARD") onChange({ ...value, group_members: [], group_member_names: [], ...(next === "STANDARD" ? {} : { import_item: null }) });
      else handleStrategyChange("STANDARD");
    } else {
      setGroupMode(null);
      handleStrategyChange(next);
    }
  };
  const [showStrategyWarning, setShowStrategyWarning] = useState(false);
  const [pendingStrategy, setPendingStrategy] = useState<PlanningStrategy | null>(null);

  const handleStrategyChange = (newStrategy: PlanningStrategy) => {
    if (value.strategy && value.strategy !== newStrategy && (value.unit_value_rows?.length || value.percentage_rows?.length)) {
      setShowStrategyWarning(true);
      setPendingStrategy(newStrategy);
    } else {
      onChange({ strategy: newStrategy, import_item: null, unit_value_rows: [], percentage_rows: [] });
    }
  };

  const handleConfirmStrategyChange = (newStrategy: PlanningStrategy) => {
    onChange({ strategy: newStrategy, import_item: null, unit_value_rows: [], percentage_rows: [] });
    setShowStrategyWarning(false);
    setPendingStrategy(null);
  };

  return (
    <section className="space-y-3 rounded-lg border border-border/70 bg-card p-3" aria-label="Allocation strategy settings">
      <div>
        <label className="mb-1 block text-xs font-semibold text-foreground">Strategy</label>
        <select
          aria-label="Allocation strategy"
          value={mode}
          onChange={(e) => handleModeChange(e.target.value as StrategyMode)}
          disabled={disabled}
          className="h-8 rounded-md border border-input bg-background px-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <option value="STANDARD">Standard (Single Item)</option>
          <option value="ITEM_GROUP">Item Group (Multiple Items)</option>
          <option value="EXISTING_GROUP">Existing Product Group</option>
          <option value="CUSTOM_GROUP">Custom Group</option>
          <option value="SPLIT_BY_UNIT_VALUE">Split by Unit Value</option>
          <option value="SPLIT_BY_PERCENT">Split by %</option>
        </select>
      </div>

      {showStrategyWarning && (
        <div className="rounded-md border border-warning/30 bg-warning/10 p-2.5" role="alert">
          <p className="mb-2 text-sm text-foreground">Changing strategy will clear existing rows. Continue?</p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => pendingStrategy && handleConfirmStrategyChange(pendingStrategy)}
              className="h-8 rounded-md bg-warning px-3 text-sm font-medium text-warning-foreground hover:bg-warning/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Continue
            </button>
            <button
              type="button"
              onClick={() => { setShowStrategyWarning(false); setPendingStrategy(null); }}
              className="h-8 rounded-md border border-input bg-background px-3 text-sm font-medium hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {mode === "STANDARD" && (
        <StandardStrategySection
          sionId={sionId ?? 0}
          importItem={value.import_item || null}
          onChange={(importItem) => onChange({ ...value, strategy: "STANDARD", import_item: importItem })}
          onItemSelected={onStandardItemSelected}
          disabled={disabled}
          error={errors.import_item}
          className="max-w-md"
          members={value.group_members ?? []}
          memberNames={value.group_member_names ?? []}
          onMembers={(ids, names) => onChange({ ...value, strategy: "STANDARD", group_members: ids, group_member_names: names })}
          conditions={value.group_member_conditions}
          onConditions={(next) => onChange({ ...value, group_member_conditions: next })}
        />
      )}

      {(mode === "ITEM_GROUP" || mode === "EXISTING_GROUP" || mode === "CUSTOM_GROUP") && (
        <ItemGroupSection
          sionId={sionId ?? 0}
          mode={mode}
          value={value}
          onChange={onChange}
          onName={onStandardItemSelected}
          disabled={disabled}
          errors={errors}
        />
      )}

      {strategy === "SPLIT_BY_UNIT_VALUE" && (
        <UnitValueStrategySection
          sionId={sionId ?? 0}
          rows={value.unit_value_rows || []}
          onChange={(rows) => onChange({ ...value, unit_value_rows: rows })}
          disabled={disabled}
          errors={errors}
        />
      )}
      {strategy === "SPLIT_BY_UNIT_VALUE" && errors.unit_value_rows && (
        <p role="alert" className="text-sm text-destructive">{errors.unit_value_rows}</p>
      )}

      {strategy === "SPLIT_BY_PERCENT" && (
        <PercentageStrategySection
          sionId={sionId ?? 0}
          rows={value.percentage_rows || []}
          onChange={(rows) => onChange({ ...value, percentage_rows: rows })}
          disabled={disabled}
          errors={errors}
        />
      )}
    </section>
  );
}

type GroupMode = "ITEM_GROUP" | "EXISTING_GROUP" | "CUSTOM_GROUP";
type StrategyMode = PlanningStrategy | GroupMode;

interface ItemGroupSectionProps {
  sionId: number;
  mode: GroupMode;
  value: any;
  onChange: (value: any) => void;
  onName?: (name: string) => void;
  disabled?: boolean;
  errors: Record<string, string>;
}

/** A group is one pool item (owns the plan row) plus member items; stored as norm-scoped memberships. */
function ItemGroupSection({ sionId, mode, value, onChange, onName, disabled = false, errors }: ItemGroupSectionProps) {
  const [groups, setGroups] = useState<SionItemGroup[]>([]);
  const [primaryName, setPrimaryName] = useState("");
  const [customName, setCustomName] = useState("");
  const members: number[] = value.group_members ?? [];
  const names: string[] = value.group_member_names ?? [];
  useEffect(() => {
    if (mode !== "EXISTING_GROUP" || !sionId) return;
    let live = true;
    fetchSionItemGroups(sionId).then((rows) => { if (live) setGroups(rows); }).catch(() => { if (live) setGroups([]); });
    return () => { live = false; };
  }, [mode, sionId]);
  const derive = (primary: string, memberNames: string[]) =>
    onName?.(mode === "CUSTOM_GROUP" && customName ? customName.toUpperCase() : [primary, ...memberNames].filter(Boolean).join(" ").toUpperCase() + (memberNames.length ? " GROUP" : ""));
  const pickGroup = (itemId: number) => {
    const group = groups.find((g) => g.import_item === itemId);
    if (!group) return onChange({ ...value, import_item: null, group_members: [], group_member_names: [] });
    setPrimaryName(group.name);
    onChange({ ...value, import_item: group.import_item, group_members: group.members.map((m) => m.id), group_member_names: group.members.map((m) => m.name) });
    onName?.(group.name);
  };
  return (
    <div className="max-w-md space-y-3">
      {mode === "EXISTING_GROUP" && (
        <div>
          <label className="block text-sm font-medium">Select Product Group</label>
          <select aria-label="Existing product group" disabled={disabled} value={value.import_item ?? ""} onChange={(e) => pickGroup(Number(e.target.value))}
            className="mt-1 h-8 w-full rounded-md border border-input bg-background px-2 text-sm">
            <option value="">{groups.length ? "Select a group..." : "No groups configured for this SION"}</option>
            {groups.map((g) => <option key={g.import_item} value={g.import_item}>{g.name} ({g.members.length + 1} items)</option>)}
          </select>
        </div>
      )}
      {mode === "CUSTOM_GROUP" && (
        <div>
          <label className="block text-sm font-medium" htmlFor="custom-group-name">Group Name</label>
          <input id="custom-group-name" disabled={disabled} value={customName} className="mt-1 h-8 w-full rounded-md border border-input bg-background px-2 text-sm"
            onChange={(e) => { setCustomName(e.target.value); onName?.(e.target.value.toUpperCase()); }} />
          <p className="mt-1 text-[10px] text-muted-foreground">Used as the rule name. The group is saved with the rule; choosing the same primary item again reuses it.</p>
        </div>
      )}
      {mode !== "EXISTING_GROUP" && (
        <div className="space-y-2">
          <label className="block text-sm font-medium">Primary item (owns the plan row)</label>
          <SionImportItemAsyncSelect
            sionId={sionId}
            value={value.import_item || null}
            onChange={(itemId, item) => { setPrimaryName(item?.name ?? ""); onChange({ ...value, import_item: itemId }); if (item) derive(item.name, names); }}
            disabled={disabled}
            error={errors.import_item}
            placeholder="Search import item..."
          />
        </div>
      )}
      <GroupMembersSelect
        value={members}
        names={names}
        excludeIds={value.import_item ? [value.import_item] : []}
        disabled={disabled}
        ariaLabel="Group items"
        conditions={value.group_member_conditions}
        autosave={sionId && value.import_item ? { sion: sionId, parent: value.import_item } : undefined}
        parentLabel={primaryName}
        parentCondition={value.group_parent_condition}
        onParentCondition={value.import_item ? (next) => onChange({ ...value, group_parent_condition: next }) : undefined}
        onConditions={(next) => onChange({ ...value, group_member_conditions: next })}
        onChange={(ids, memberNames) => { onChange({ ...value, group_members: ids, group_member_names: memberNames }); derive(primaryName, memberNames); }}
      />
      <p className="text-xs text-muted-foreground" aria-live="polite">Selected Items: {members.length + (value.import_item ? 1 : 0)}</p>
      {errors.group_members && <p role="alert" className="text-sm text-destructive">{errors.group_members}</p>}
    </div>
  );
}

interface StandardStrategySectionProps {
  sionId: number;
  importItem: number | null;
  onChange: (itemId: number | null) => void;
  onItemSelected?: (name: string) => void;
  disabled?: boolean;
  error?: string;
  className?: string;
  members?: number[];
  memberNames?: string[];
  onMembers?: (ids: number[], names: string[]) => void;
  conditions?: Record<string, RuleGroup>;
  onConditions?: (next: Record<string, RuleGroup>) => void;
}

function StandardStrategySection({
  sionId,
  importItem,
  onChange,
  disabled = false,
  error,
  className,
  onItemSelected,
  members = [],
  memberNames = [],
  onMembers,
  conditions,
  onConditions,
}: StandardStrategySectionProps) {
  return (
    <div className={`space-y-2 ${className || ""}`}>
      <label className="block text-sm font-medium">Select Import Item</label>
      <SionImportItemAsyncSelect
        sionId={sionId}
        value={importItem}
        onChange={(itemId, item) => {
          onChange(itemId);
          if (item) onItemSelected?.(item.name);
        }}
        disabled={disabled}
        error={error}
        placeholder="Search import item..."
      />
      <p className="text-xs text-muted-foreground">Rule name will be auto-derived from the selected item.</p>
      {onMembers && (
        <GroupMembersSelect
          value={members}
          names={memberNames}
          excludeIds={importItem ? [importItem] : []}
          disabled={disabled}
          ariaLabel="Group items"
          onChange={onMembers}
          conditions={conditions}
          onConditions={onConditions}
        />
      )}
    </div>
  );
}

interface UnitValueStrategySectionProps {
  sionId: number;
  rows: UnitValueRow[];
  onChange: (rows: UnitValueRow[]) => void;
  disabled?: boolean;
  errors?: Record<string, string>;
}

function UnitValueStrategySection({
  sionId,
  rows,
  onChange,
  disabled = false,
  errors: _errors = {},
}: UnitValueStrategySectionProps) {
  const CIF_RESTRICTION_OPTIONS = ["", "2", "3", "5", "10"];

  const addRow = () => {
    onChange([...rows, { import_item: 0, min_unit_price: "0", max_unit_price: "0", preferred_unit_price: "0", cif_restriction_percentage: null }]);
  };

  const updateRow = (index: number, field: keyof UnitValueRow, value: any) => {
    onChange(rows.map((row, rowIndex) =>
      rowIndex === index ? { ...row, [field]: value } : row,
    ));
  };

  const removeRow = (index: number) => {
    onChange(rows.filter((_, i) => i !== index));
  };

  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground">Select import items and define price ranges for allocation.</p>
      {rows.map((row, idx) => (
        <div key={idx} className="space-y-2 rounded-md border border-border/70 bg-muted/20 p-2.5">
          <SionImportItemAsyncSelect
            sionId={sionId}
            value={row.import_item || null}
            onChange={(itemId) => updateRow(idx, "import_item", itemId || 0)}
            disabled={disabled}
            placeholder="Search import item..."
          />
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-xs text-muted-foreground">Min Unit Price</label>
              <input
                aria-label={`Minimum unit price row ${idx + 1}`}
                type="text"
                value={row.min_unit_price}
                inputMode="decimal"
                onChange={(e) => /^\d*(\.\d*)?$/.test(e.target.value) && updateRow(idx, "min_unit_price", e.target.value)}
                disabled={disabled}
                className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder="0.00"
              />
            </div>
            <div>
              <label className="text-xs text-muted-foreground">Max Unit Price</label>
              <input
                aria-label={`Maximum unit price row ${idx + 1}`}
                type="text"
                value={row.max_unit_price}
                inputMode="decimal"
                onChange={(e) => /^\d*(\.\d*)?$/.test(e.target.value) && updateRow(idx, "max_unit_price", e.target.value)}
                disabled={disabled}
                className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder="0.00"
              />
            </div>
            <div>
              <label className="text-xs text-muted-foreground">Preferred Unit Price</label>
              <input
                type="text"
                value={row.preferred_unit_price}
                inputMode="decimal"
                onChange={(e) => /^\d*(\.\d*)?$/.test(e.target.value) && updateRow(idx, "preferred_unit_price", e.target.value)}
                disabled={disabled}
                className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder="0.00"
              />
            </div>
          </div>
          <div>
            <label className="text-xs text-muted-foreground">CIF Restriction (% of item total CIF)</label>
            <select
              aria-label={`CIF restriction percentage row ${idx + 1}`}
              value={row.cif_restriction_percentage ?? ""}
              onChange={(e) => updateRow(idx, "cif_restriction_percentage", e.target.value || null)}
              disabled={disabled}
              className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="">No restriction</option>
              <option value="2">2%</option>
              <option value="3">3%</option>
              <option value="5">5%</option>
              <option value="10">10%</option>
            </select>
            <p className="mt-1 text-[10px] text-muted-foreground">Skip planning if debited + allotted CIF exceeds this % of item total CIF</p>
          </div>
          <button
            type="button"
            onClick={() => removeRow(idx)}
            disabled={disabled}
            className="text-xs font-medium text-destructive hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Remove
          </button>
        </div>
      ))}
      <button
        type="button"
        onClick={addRow}
        disabled={disabled}
        className="h-8 rounded-md bg-primary px-3 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:pointer-events-none disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        + Add Item
      </button>
    </div>
  );
}

interface PercentageStrategySectionProps {
  sionId: number;
  rows: PercentageRow[];
  onChange: (rows: PercentageRow[]) => void;
  disabled?: boolean;
  errors?: Record<string, string>;
}

function PercentageStrategySection({
  sionId,
  rows,
  onChange,
  disabled = false,
  errors: _errors = {},
}: PercentageStrategySectionProps) {
  const totalPercentage = rows.reduce((sum, row) => sum + parseFloat(row.percentage || "0"), 0);

  const addRow = () => {
    onChange([...rows, { import_item: 0, percentage: "0", unit_price: "0", cif_restriction_percentage: null }]);
  };

  const updateRow = (index: number, field: keyof PercentageRow, value: any) => {
    onChange(rows.map((row, rowIndex) =>
      rowIndex === index ? { ...row, [field]: value } : row,
    ));
  };

  const removeRow = (index: number) => {
    onChange(rows.filter((_, i) => i !== index));
  };

  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground">Percentages must sum to 100%. Each row has its own unit price for CIF calculation.</p>
      {rows.map((row, idx) => (
        <div key={idx} className="space-y-2 rounded-md border border-border/70 bg-muted/20 p-2.5">
          <SionImportItemAsyncSelect
            sionId={sionId}
            value={row.import_item || null}
            onChange={(itemId) => updateRow(idx, "import_item", itemId || 0)}
            disabled={disabled}
            excludeIds={rows
              .filter((r, i) => i !== idx && r.import_item)
              .map((r) => r.import_item)
              .filter((id) => id > 0)}
            placeholder="Search import item..."
          />
          <GroupMembersSelect
            value={row.group_members ?? []}
            names={row.group_member_names}
            conditions={row.group_member_conditions}
            autosave={sionId && row.import_item ? { sion: sionId, parent: row.import_item } : undefined}
            parentCondition={row.group_parent_condition}
            onParentCondition={row.import_item ? (next) => onChange(rows.map((r, i) => (i === idx ? { ...r, group_parent_condition: next } : r))) : undefined}
            onConditions={(next) => onChange(rows.map((r, i) => (i === idx ? { ...r, group_member_conditions: next } : r)))}
            disabled={disabled || !row.import_item}
            excludeIds={rows.map((r) => r.import_item).filter((id) => id > 0)}
            onChange={(ids, names) => onChange(rows.map((r, i) => (i === idx ? { ...r, group_members: ids, group_member_names: names } : r)))}
          />
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-xs text-muted-foreground">Percentage</label>
              <input
                aria-label={`Percentage row ${idx + 1}`}
                type="text"
                value={row.percentage}
                inputMode="decimal"
                onChange={(e) => /^\d*(\.\d*)?$/.test(e.target.value) && updateRow(idx, "percentage", e.target.value)}
                disabled={disabled}
                className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder="0.00"
              />
            </div>
            <div>
              <label className="text-xs text-muted-foreground">Unit Price</label>
              <input
                aria-label={`Unit price row ${idx + 1}`}
                type="text"
                value={row.unit_price}
                inputMode="decimal"
                onChange={(e) => /^\d*(\.\d*)?$/.test(e.target.value) && updateRow(idx, "unit_price", e.target.value)}
                disabled={disabled}
                className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder="0.00"
              />
            </div>
            <div>
              <label className="text-xs text-muted-foreground">CIF Restriction</label>
              <select
                aria-label={`CIF restriction percentage row ${idx + 1}`}
                value={row.cif_restriction_percentage ?? ""}
                onChange={(e) => updateRow(idx, "cif_restriction_percentage", e.target.value || null)}
                disabled={disabled}
                className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="">No restriction</option>
                <option value="2">2%</option>
                <option value="3">3%</option>
                <option value="5">5%</option>
                <option value="10">10%</option>
              </select>
            </div>
          </div>
          <p className="text-[10px] text-muted-foreground">Skip planning if debited + allotted CIF exceeds selected % of item total CIF</p>
          <button
            type="button"
            onClick={() => removeRow(idx)}
            disabled={disabled}
            className="text-xs font-medium text-destructive hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Remove
          </button>
        </div>
      ))}
      <div className="rounded-md border border-primary/20 bg-primary/5 p-2">
        <p className="text-sm font-medium">Total: {totalPercentage.toFixed(2)}%</p>
        {Math.abs(totalPercentage - 100) > 0.001 && (
          <p className="text-xs text-destructive">
            {totalPercentage < 100
              ? `${(100 - totalPercentage).toFixed(2)}% remaining — Percentages must total 100%.`
              : `${(totalPercentage - 100).toFixed(2)}% over — Percentages must total 100%.`}
          </p>
        )}
      </div>
      <button
        type="button"
        onClick={addRow}
        disabled={disabled}
        className="h-8 rounded-md bg-primary px-3 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:pointer-events-none disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        + Add Item
      </button>
    </div>
  );
}
