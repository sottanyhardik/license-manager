import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import HybridSelect from "@/components/HybridSelect";
import { Button } from "@/components/ui/button";
import api from "../../api/axios";
import { apiErrorMessage } from "./apiErrorMessage";

const PARENTS = "masters/item-name-norm-memberships/";
const CHILDREN = "masters/item-name-child-memberships/";

type NormMembership = { id: number; norm_code: string; is_active: boolean };
type ChildMembership = { id: number; product_name: string; is_active: boolean };
type Preview = {
    independent_mappings: number;
    ambiguous_planning_rows: number;
    open_planning_rows: number;
    posted_boe_references: number;
    posted_allotment_references: number;
    can_map_to_parent: boolean;
    can_unmap: boolean;
    preview_token: string;
};
type Choice = "map_to_parent" | "unmap";

async function listRows<T>(url: string, params: Record<string, number>): Promise<T[]> {
    const rows: T[] = [];
    for (let page = 1; ; page += 1) {
        const { data } = await api.get<{ results: T[]; next: string | null }>(url, {
            params: { ...params, page, page_size: 200 },
        });
        rows.push(...data.results);
        if (!data.next) return rows;
    }
}

export default function ItemNameNormMemberships({ itemId, canWrite }: { itemId: number; canWrite: boolean }) {
    const queryClient = useQueryClient();
    const [selected, setSelected] = useState<number | null>(null);
    const [norm, setNorm] = useState<number | null>(null);
    const [product, setProduct] = useState<number | null>(null);
    const [reviewId, setReviewId] = useState<number | null>(null);
    const [choice, setChoice] = useState<Choice>("map_to_parent");
    const parents = useQuery({
        queryKey: ["item-name-norm-memberships", itemId],
        queryFn: () => listRows<NormMembership>(PARENTS, { parent: itemId }),
    });
    const membership = parents.data?.find(row => row.id === selected) ?? parents.data?.[0];
    const children = useQuery({
        queryKey: ["item-name-child-memberships", membership?.id],
        queryFn: () => listRows<ChildMembership>(CHILDREN, { norm_parent: membership!.id }),
        enabled: membership !== undefined,
    });
    const preview = useQuery({
        queryKey: ["item-name-membership-preview", reviewId],
        queryFn: async () => (await api.get<Preview>(`${CHILDREN}${reviewId}/retirement-preview/`)).data,
        enabled: reviewId !== null,
        staleTime: 0,
    });
    const write = useMutation({
        mutationFn: async (run: () => Promise<unknown>) => run(),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: ["item-name-norm-memberships", itemId] });
            void queryClient.invalidateQueries({ queryKey: ["item-name-child-memberships"] });
            void queryClient.invalidateQueries({ queryKey: ["item-name-membership-preview"] });
        },
    });
    const error = parents.error ?? children.error ?? (reviewId !== null ? preview.error : null) ?? write.error;

    return (
        <div className="space-y-4">
            {error && <p role="alert" className="text-sm text-destructive">{apiErrorMessage(error, "Could not update norm membership")}</p>}
            {parents.isPending && <p role="status">Loading norm memberships…</p>}
            {!parents.isPending && !parents.data?.length && <p>No norm memberships.</p>}
            {canWrite && (
                <div className="flex flex-wrap items-end gap-2">
                    <div className="min-w-52">
                        <label htmlFor="item-name-membership-norm" className="text-sm">SION norm</label>
                        <HybridSelect inputId="item-name-membership-norm" value={norm} onChange={value => setNorm(value ? Number(value) : null)}
                            fieldMeta={{ fk_endpoint: "/masters/sion-classes/?is_active=true", label_field: "norm_class" }} />
                    </div>
                    <Button type="button" disabled={!norm || write.isPending} onClick={() => write.mutate(async () => {
                        const { data } = await api.post<NormMembership>(PARENTS, { norm, parent: itemId });
                        setSelected(data.id);
                        setNorm(null);
                    })}>Add norm membership</Button>
                </div>
            )}
            {membership && (
                <div className="space-y-3">
                    <label className="block text-sm">
                        Norm membership
                        <select className="ml-2 rounded border bg-background p-1" value={membership.id} onChange={event => {
                            setSelected(Number(event.target.value));
                            setReviewId(null);
                        }}>
                            {parents.data?.map(row => <option key={row.id} value={row.id}>{row.norm_code}{row.is_active ? "" : " (inactive)"}</option>)}
                        </select>
                    </label>
                    {canWrite && !membership.is_active && <Button type="button" variant="outline" size="sm"
                        disabled={write.isPending} onClick={() => write.mutate(() => api.patch(`${PARENTS}${membership.id}/`, { is_active: true }))}>
                        Reactivate norm membership
                    </Button>}
                    {canWrite && membership.is_active && (
                        <div className="flex flex-wrap items-end gap-2">
                            <div className="min-w-52">
                                <label htmlFor="item-name-membership-product" className="text-sm">Product</label>
                                <HybridSelect inputId="item-name-membership-product" value={product} onChange={value => setProduct(value ? Number(value) : null)}
                                    fieldMeta={{ fk_endpoint: "/masters/item-names/?is_active=true", label_field: "name" }} />
                            </div>
                            <Button type="button" disabled={!product || product === itemId || write.isPending} onClick={() => write.mutate(async () => {
                                await api.post(CHILDREN, { norm_parent: membership.id, product });
                                setProduct(null);
                            })}>Add product</Button>
                        </div>
                    )}
                    {children.isPending && <p role="status">Loading products…</p>}
                    {children.data?.length === 0 && <p>Standalone in this norm.</p>}
                    <ul className="space-y-2">
                        {children.data?.map(child => (
                            <li className="flex flex-wrap items-center gap-2" key={child.id}>
                                <span>{child.product_name}{child.is_active ? "" : " (retired)"}</span>
                                {canWrite && child.is_active && <Button type="button" variant="outline" size="sm" onClick={() => {
                                    write.reset();
                                    setChoice("map_to_parent");
                                    if (reviewId === child.id) void preview.refetch();
                                    setReviewId(child.id);
                                }}>Review retirement</Button>}
                                {canWrite && membership.is_active && !child.is_active && <Button type="button" variant="outline" size="sm"
                                    disabled={write.isPending} onClick={() => write.mutate(() => api.patch(`${CHILDREN}${child.id}/`, { is_active: true }))}>
                                    Reactivate product
                                </Button>}
                            </li>
                        ))}
                    </ul>
                    {reviewId !== null && preview.isFetching && <p role="status">Checking dependencies…</p>}
                    {reviewId !== null && preview.data && !preview.isFetching && (
                        <div className="space-y-2 rounded border p-3 text-sm">
                            <p>Independent mappings {preview.data.independent_mappings} · Ambiguous plans {preview.data.ambiguous_planning_rows} · Open plans {preview.data.open_planning_rows}</p>
                            <p>Posted BOEs {preview.data.posted_boe_references} · Posted allotments {preview.data.posted_allotment_references}</p>
                            <p>An import mapping must explicitly identify this child membership to be eligible for reassignment or unmapping. Open plans keep their quantities and are marked for review. Posted links keep their original attribution.</p>
                            <label className="block"><input type="radio" checked={choice === "map_to_parent"} disabled={!preview.data.can_map_to_parent}
                                onChange={() => setChoice("map_to_parent")} /> Map verified usage to parent</label>
                            <label className="block"><input type="radio" checked={choice === "unmap"} disabled={!preview.data.can_unmap}
                                onChange={() => setChoice("unmap")} /> Unmap eligible usage</label>
                            <div className="flex gap-2">
                                <Button type="button" variant="destructive" disabled={write.isPending || !(choice === "map_to_parent" ? preview.data.can_map_to_parent : preview.data.can_unmap)}
                                    onClick={() => write.mutate(async () => {
                                        await api.delete(`${CHILDREN}${reviewId}/`, { data: { choice, preview_token: preview.data!.preview_token } });
                                        setReviewId(null);
                                    })}>Confirm retirement</Button>
                                <Button type="button" variant="outline" onClick={() => setReviewId(null)}>Cancel</Button>
                            </div>
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}
