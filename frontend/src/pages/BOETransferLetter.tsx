import { useEffect, useState, type ReactNode } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ArrowLeft, RefreshCw } from "lucide-react";

import api from "../api/axios";
import TransferLetterForm from "../components/TransferLetterForm";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import PageHeader from "@/components/PageHeader";
import { Skeleton } from "@/components/ui/skeleton";

function Detail({ label, value, mono }: { label: string; value: ReactNode; mono?: boolean }) {
    return (
        <div>
            <div className="text-xs text-muted-foreground">{label}</div>
            <div className={`text-sm font-medium text-foreground ${mono ? "font-mono tabular-nums" : ""}`}>{value ?? "—"}</div>
        </div>
    );
}

export default function BOETransferLetter({ boeId: propId, isModal = false, onClose: _onClose }: { boeId?: number | string; isModal?: boolean; onClose?: () => void }) {
    const { id: paramId } = useParams();
    const navigate = useNavigate();
    const id = propId || paramId;

    const [boe, setBoe] = useState<Record<string, any> | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string>("");

    const [attempt, setAttempt] = useState(0);

    useEffect(() => {
        const fetchBOE = async () => {
            setLoading(true);
            setError("");
            try {
                const { data } = await api.get(`bill-of-entries/${id}/`);
                setBoe(data);
            } catch {
                setError("Failed to load BOE details");
            } finally {
                setLoading(false);
            }
        };
        fetchBOE();
    }, [id, attempt]);

    if (loading) return (
        <div role="status" aria-busy="true" aria-label="Loading BOE" className="space-y-3 py-1">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-64 w-full" />
        </div>
    );

    return (
        <div className={isModal ? "" : "space-y-3 py-1"}>
            {!isModal && (
                <PageHeader
                    pretitle="Documents"
                    title="Generate Transfer Letter"
                    description={boe?.bill_of_entry_number ? `BOE ${boe.bill_of_entry_number}` : undefined}
                    actions={<Button variant="outline" size="sm" onClick={() => navigate("/bill-of-entries")}>
                        <ArrowLeft className="size-4" />Back to BOE List
                    </Button>}
                />
            )}

            {error && (
                <div role="alert" className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive">
                    <span>{error}</span>
                    <Button variant="outline" size="sm" onClick={() => setAttempt((n) => n + 1)}>
                        <RefreshCw className="size-4" />Retry
                    </Button>
                </div>
            )}

            {boe && (
                <>
                    <Card>
                        <CardContent className="grid grid-cols-2 gap-x-4 gap-y-3 p-3 md:grid-cols-4">
                            <Detail label="BOE Number" mono value={boe.bill_of_entry_number} />
                            <Detail label="BOE Date" mono value={boe.bill_of_entry_date} />
                            <Detail label="Company" value={boe.company_name || boe.company?.name} />
                            <Detail label="Total Items" mono value={boe.item_details?.length || 0} />
                        </CardContent>
                    </Card>

                    <TransferLetterForm
                        instanceId={id}
                        instanceType="boe"
                        instanceIdentifier={boe.bill_of_entry_number}
                        items={boe.item_details?.map((detail) => ({
                            id: detail.id,
                            license_number: detail.license_number || "-",
                            cif_fc: detail.cif_fc,
                            purchase_status: detail.purchase_status || "N/A",
                        })) || []}
                        onSuccess={(msg) => toast.success(msg)}
                        onError={(msg) => toast.error(msg)}
                    />
                </>
            )}
        </div>
    );
}
