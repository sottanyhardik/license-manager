import api from "@/api/axios";
import { fetchAllPages } from "@/hooks/fetchAllPages";

export type AllocationTargetPayload = {
    id?: number;
    target_item?: number | null;
    target_item_name?: string | null;
    target_group?: number | null;
    target_group_name?: string | null;
    name: string;
    priority: number;
    percentage: string;
    unit_price?: string | null;
    min_rate?: string | null;
    max_rate?: string | null;
    quantity_capacity?: string | null;
    cif_capacity?: string | null;
    is_active: boolean;
    config?: Record<string, unknown>;
};

export type AllocationPriceBandPayload = {
    id?: number;
    name: string;
    priority: number;
    minimum?: string | null;
    maximum?: string | null;
    include_minimum: boolean;
    include_maximum: boolean;
    target_rate?: string | null;
    max_rate?: string | null;
    config?: Record<string, unknown>;
};

export type AllocationConfigurationPayload = {
    id?: number;
    uid?: string;
    license: number;
    license_number?: string;
    sion: number;
    sion_code?: string;
    name: string;
    description?: string;
    status?: "DRAFT" | "PUBLISHED" | string;
    version?: number;
    allocation_method: string;
    percentage_basis: string;
    shortfall_behaviour: string;
    config?: Record<string, unknown>;
    targets: AllocationTargetPayload[];
    price_bands: AllocationPriceBandPayload[];
    published_at?: string | null;
    published_by_username?: string | null;
    created_on?: string;
    modified_on?: string;
};

export type AllocationSimulationSource = {
    source_id?: string;
    quantity: string;
    cif: string;
    unit?: string;
    currency?: string;
    eligible_quantity?: string;
    available_quantity?: string;
    eligible_cif?: string;
    available_cif?: string;
    configured_value_basis?: string;
};
type SavedAllocationSource = { source_import_item: number; configured_value_basis?: string };

export type AllocationSimulationDetail = {
    source_id: string;
    target_id: string;
    quantity: string;
    cif: string;
    actual_rate: string;
    priority: number;
    metadata: Record<string, unknown>;
};

export type AllocationSimulationResult = {
    run?: number;
    configuration: number;
    configuration_version: number;
    is_simulation: boolean;
    details: AllocationSimulationDetail[];
    unallocated_quantity: string;
    unallocated_cif: string;
    reconciliation: Record<string, string>;
    warnings: string[];
};

export type AllocationImportGroup = {
    id?: number;
    license: number;
    sion: number | null;
    name: string;
    distribution_method: string;
    members: { import_item: number; priority: number; is_active: boolean }[];
};

export type CommittedPlanLine = {
    id: number;
    item_description: string;
    serial_number: number;
    item_name_label: string;
    planned_quantity: string;
    planned_cif_fc: string;
    effective_remaining_quantity: string;
    effective_remaining_cif: string;
    boe_used_quantity: string;
    boe_used_cif: string;
    unlinked_allotment_quantity: string;
    unlinked_allotment_cif: string;
    allocation_provenance?: { allocation_configuration_id?: number; allocation_run_id?: number };
};

function rows<T>(data: unknown): T[] {
    if (Array.isArray(data)) return data as T[];
    if (data && typeof data === "object" && Array.isArray((data as { results?: unknown[] }).results)) return (data as { results: T[] }).results;
    return [];
}

export async function fetchAllocationConfigurations(params: { license?: number | string | null; sion?: number | string | null; status?: string } = {}): Promise<AllocationConfigurationPayload[]> {
    const { data } = await api.get("allocation-configurations/", { params });
    return rows<AllocationConfigurationPayload>(data);
}

export async function createAllocationConfiguration(payload: AllocationConfigurationPayload): Promise<AllocationConfigurationPayload> {
    return (await api.post("allocation-configurations/", payload)).data;
}

export async function updateAllocationConfiguration(id: number, payload: Partial<AllocationConfigurationPayload>): Promise<AllocationConfigurationPayload> {
    return (await api.patch(`allocation-configurations/${id}/`, payload)).data;
}

export async function publishAllocationConfiguration(id: number): Promise<AllocationConfigurationPayload> {
    return (await api.post(`allocation-configurations/${id}/publish/`, {})).data;
}

export async function simulateAllocationConfiguration(id: number, source: AllocationSimulationSource | SavedAllocationSource): Promise<AllocationSimulationResult> {
    return (await api.post(`allocation-configurations/${id}/simulate/`, { source })).data;
}

export async function commitAllocationRun(id: number, sourceImportItem: number, configuredValueBasis?: string): Promise<AllocationSimulationResult> {
    const source = { source_import_item: sourceImportItem, configured_value_basis: configuredValueBasis };
    return (await api.post(`allocation-configurations/${id}/commit-run/`, { source })).data;
}

export async function fetchAllocationImportGroups(license: number): Promise<AllocationImportGroup[]> {
    return fetchAllPages<AllocationImportGroup>("import-item-groups/", { license, is_active: true });
}

export async function createAllocationImportGroup(group: AllocationImportGroup): Promise<AllocationImportGroup> {
    return (await api.post("import-item-groups/", group)).data;
}

export async function fetchCommittedPlanLines(license: number): Promise<CommittedPlanLine[]> {
    return fetchAllPages<CommittedPlanLine>("license-item-plans/", { license });
}
