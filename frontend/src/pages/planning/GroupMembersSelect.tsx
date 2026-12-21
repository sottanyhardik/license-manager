import AsyncSelect from "react-select/async";

import api from "@/api/axios";

type Option = { value: number; label: string };

interface Props {
  value: number[];
  names?: string[];
  onChange: (ids: number[], names: string[]) => void;
  excludeIds?: number[];
  disabled?: boolean;
  ariaLabel?: string;
}

async function searchItemNames(search: string): Promise<Option[]> {
  const { data } = await api.get("masters/item-names/", { params: { search, is_active: true, page_size: 25 } });
  return ((data?.results ?? data ?? []) as { id: number; name: string }[]).map((item) => ({ value: item.id, label: item.name }));
}

/** Extra items that form one shared pool with the row's item (their usage counts against the row). */
export function GroupMembersSelect({ value, names = [], onChange, excludeIds = [], disabled = false, ariaLabel = "Group members" }: Props) {
  const selected: Option[] = value.map((id, i) => ({ value: id, label: names[i] ?? String(id) }));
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
      <p className="mt-1 text-[10px] text-muted-foreground">
        Selected items and this row's item plan as one group: their combined usage counts against this row's percentage.
      </p>
    </div>
  );
}
