import { useEffect, useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2, RefreshCw } from "lucide-react";

import PageHeader from "@/components/PageHeader";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from "@/components/ui/table";
import {
    confirmPlanningGroup,
    fetchPlanningGroups,
    previewPlanningGroup,
    type PlanningGroup,
    type PlanningGroupPreview,
} from "@/api/planningGroupApi";

type Notice = { kind: "success" | "error"; message: string } | null;


function directSaleSourceLabel(status: unknown): string | null {
    if (status === "INCOMPLETE") return "Direct-sale source incomplete";
    if (status === "VERIFIED_ZERO") return "Direct-sale source verified zero";
    if (status === "VERIFIED_SOURCE_ROWS") return "Direct-sale source verified";
    return null;
}

function apiErrorMessage(error: unknown): string {
    const response = (error as { response?: { data?: { detail?: string; code?: string } } }).response;
    return response?.data?.detail || response?.data?.code || "The request could not be completed.";
}

export default function PlanningGroupWorkspace() {
    const [groups, setGroups] = useState<PlanningGroup[]>([]);
    const [selectedGroupId, setSelectedGroupId] = useState<number | null>(null);
    const [totalQuantity, setTotalQuantity] = useState("500.000");
    const [totalCif, setTotalCif] = useState("1000.00");
    const [preview, setPreview] = useState<PlanningGroupPreview | null>(null);
    const [loadingGroups, setLoadingGroups] = useState(true);
    const [previewing, setPreviewing] = useState(false);
    const [confirming, setConfirming] = useState(false);
    const [notice, setNotice] = useState<Notice>(null);

    useEffect(() => {
        let cancelled = false;
        setLoadingGroups(true);
        fetchPlanningGroups({ is_active: true })
            .then((rows) => {
                if (cancelled) return;
                setGroups(rows);
                setSelectedGroupId((current) => current ?? rows[0]?.id ?? null);
            })
            .catch((error) => {
                if (!cancelled) setNotice({ kind: "error", message: apiErrorMessage(error) });
            })
            .finally(() => {
                if (!cancelled) setLoadingGroups(false);
            });
        return () => { cancelled = true; };
    }, []);

    const selectedGroup = useMemo(
        () => groups.find((group) => group.id === selectedGroupId) ?? null,
        [groups, selectedGroupId],
    );

    async function handlePreview() {
        if (!selectedGroupId) return;
        setPreviewing(true);
        setNotice(null);
        try {
            const result = await previewPlanningGroup(selectedGroupId, totalQuantity, totalCif);
            setPreview(result);
        } catch (error) {
            setPreview(null);
            setNotice({ kind: "error", message: apiErrorMessage(error) });
        } finally {
            setPreviewing(false);
        }
    }

    async function handleConfirm() {
        if (!selectedGroupId || !preview?.input_fingerprint) return;
        setConfirming(true);
        setNotice(null);
        try {
            const result = await confirmPlanningGroup(selectedGroupId, totalQuantity, totalCif, preview.input_fingerprint);
            const count = result.plan_lines.length;
            setNotice({ kind: "success", message: `Confirmed ${count} plan ${count === 1 ? "line" : "lines"}.` });
        } catch (error) {
            setNotice({ kind: "error", message: apiErrorMessage(error) });
        } finally {
            setConfirming(false);
        }
    }

    return (
        <div className="min-h-screen bg-background">
            <PageHeader
                pretitle="Planning"
                title="Planning Groups"
                description="Preview owner-configured group allocations against live entitlement and confirm with a current fingerprint."
            />

            {notice && (
                <Alert variant={notice.kind === "error" ? "destructive" : "default"} className="mb-4">
                    {notice.kind === "error" ? <AlertCircle className="size-4" /> : <CheckCircle2 className="size-4" />}
                    <AlertTitle>{notice.kind === "error" ? "Action required" : "Confirmation saved"}</AlertTitle>
                    <AlertDescription>{notice.message}</AlertDescription>
                </Alert>
            )}

            <div className="grid gap-4 xl:grid-cols-[minmax(280px,360px)_1fr]">
                <Card>
                    <CardHeader>
                        <CardTitle>Groups</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-3">
                        {loadingGroups && <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" /> Loading groups…</div>}
                        {!loadingGroups && groups.length === 0 && <p className="text-sm text-muted-foreground">No active planning groups are available.</p>}
                        {groups.map((group) => (
                            <button
                                type="button"
                                key={group.id}
                                className={`w-full rounded-md border p-3 text-left transition hover:bg-muted ${group.id === selectedGroupId ? "border-primary bg-muted" : "border-border"}`}
                                onClick={() => { setSelectedGroupId(group.id); setPreview(null); setNotice(null); }}
                            >
                                <div className="font-medium">{group.name}</div>
                                <div className="mt-1 flex flex-wrap gap-2 text-xs text-muted-foreground">
                                    <Badge variant="secondary">{group.planning_mode}</Badge>
                                    <span>Priority {group.priority}</span>
                                </div>
                            </button>
                        ))}
                    </CardContent>
                </Card>

                <div className="space-y-4">
                    <Card>
                        <CardHeader>
                            <CardTitle>{selectedGroup?.name ?? "Select a planning group"}</CardTitle>
                        </CardHeader>
                        <CardContent className="space-y-4">
                            {selectedGroup && (
                                <div className="grid gap-3 md:grid-cols-2">
                                    <div className="space-y-2">
                                        <Label htmlFor="planning-total-quantity">Total quantity</Label>
                                        <Input id="planning-total-quantity" value={totalQuantity} onChange={(event) => setTotalQuantity(event.target.value)} />
                                    </div>
                                    <div className="space-y-2">
                                        <Label htmlFor="planning-total-cif">Total CIF</Label>
                                        <Input id="planning-total-cif" value={totalCif} onChange={(event) => setTotalCif(event.target.value)} />
                                    </div>
                                </div>
                            )}
                            <div className="flex flex-wrap gap-2">
                                <Button onClick={handlePreview} disabled={!selectedGroupId || previewing}>
                                    {previewing ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />}
                                    Preview allocations
                                </Button>
                                <Button variant="secondary" onClick={handleConfirm} disabled={!preview?.input_fingerprint || confirming}>
                                    {confirming && <Loader2 className="size-4 animate-spin" />}
                                    Confirm preview
                                </Button>
                            </div>
                        </CardContent>
                    </Card>

                    {preview && (
                        <Card>
                            <CardHeader>
                                <CardTitle>Preview result</CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-4">
                                <div className="grid gap-3 text-sm md:grid-cols-4">
                                    <div><div className="text-muted-foreground">Quantity</div><div className="font-medium">{preview.utilized_quantity}</div></div>
                                    <div><div className="text-muted-foreground">CIF</div><div className="font-medium">{preview.utilized_cif}</div></div>
                                    <div><div className="text-muted-foreground">Remaining quantity</div><div className="font-medium">{preview.remaining_quantity}</div></div>
                                    <div><div className="text-muted-foreground">Fingerprint</div><div className="font-mono text-xs">{preview.input_fingerprint}</div></div>
                                </div>
                                {preview.residual_explanation && <p className="text-sm text-muted-foreground">{preview.residual_explanation}</p>}
                                <Table>
                                    <TableHeader>
                                        <TableRow>
                                            <TableHead>Canonical product</TableHead>
                                            <TableHead>SION</TableHead>
                                            <TableHead className="text-right">Quantity</TableHead>
                                            <TableHead className="text-right">CIF</TableHead>
                                            <TableHead className="text-right">Rate</TableHead>
                                            <TableHead>Status</TableHead>
                                        </TableRow>
                                    </TableHeader>
                                    <TableBody>
                                        {preview.allocations.map((allocation) => (
                                            <TableRow key={allocation.key}>
                                                <TableCell>{allocation.canonical_item_name}</TableCell>
                                                <TableCell>{allocation.sion_norm || "—"}</TableCell>
                                                <TableCell className="text-right">{allocation.quantity}</TableCell>
                                                <TableCell className="text-right">{allocation.cif}</TableCell>
                                                <TableCell className="text-right">{allocation.rate}</TableCell>
                                                <TableCell>
                                                    <div className="space-y-1">
                                                        <div>{allocation.status}{allocation.reason ? ` · ${allocation.reason}` : ""}</div>
                                                        {directSaleSourceLabel(allocation.provenance?.direct_sale_source_status) && (
                                                            <Badge
                                                                variant={allocation.provenance.direct_sale_source_status === "INCOMPLETE" ? "destructive" : "secondary"}
                                                            >
                                                                {directSaleSourceLabel(allocation.provenance.direct_sale_source_status)}
                                                            </Badge>
                                                        )}
                                                    </div>
                                                </TableCell>
                                            </TableRow>
                                        ))}
                                    </TableBody>
                                </Table>
                            </CardContent>
                        </Card>
                    )}
                </div>
            </div>
        </div>
    );
}
