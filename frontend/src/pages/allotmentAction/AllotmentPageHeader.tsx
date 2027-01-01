import { ArrowLeft, FileText, Files, Network, PenSquare } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import api from "../../api/axios";

interface Props {
    id: string | number;
    allotment: Record<string, any> | undefined;
    onCopy: () => void;
    onShowTransferLetter: () => void;
    onError: (message: string) => void;
}

/** Title bar of the full-page Allocate screen: Edit, Copy, Download PDF, Transfer Letter, Back. */
export default function AllotmentPageHeader({ id, allotment, onCopy, onShowTransferLetter, onError }: Props) {
    const navigate = useNavigate();
    return (
        <div className="mb-2 flex shrink-0 flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card px-3 py-2">
            <div>
                <h1 className="text-lg font-semibold text-foreground flex items-center gap-1.5">
                    <Network className="size-4" aria-hidden="true" />
                    Allocate License Items
                </h1>
                {allotment && (
                    <p className="text-sm text-muted-foreground">
                        {allotment.item_name}
                        {allotment.invoice && <span className="ml-2">— Invoice #{allotment.invoice}</span>}
                    </p>
                )}
            </div>
            <div className="flex gap-2 flex-wrap">
                <Button variant="outline" size="sm"
                    onClick={() => {
                        sessionStorage.setItem('allotmentListFilters', JSON.stringify({ returnTo: 'edit', timestamp: new Date().getTime() }));
                        navigate(`/allotments/${id}/edit`);
                    }}
                    title="Edit Allotment"
                >
                    <PenSquare className="size-4" aria-hidden="true" />Edit
                </Button>
                <Button variant="outline" size="sm"
                    onClick={onCopy}
                    title="Create a copy of this allotment"
                >
                    <Files className="size-4" aria-hidden="true" />Copy
                </Button>
                <Button size="sm"
                    onClick={async () => {
                        try {
                            const response = await api.get(`allotment-actions/${id}/generate-pdf/`, { responseType: 'blob' });
                            const url = window.URL.createObjectURL(new Blob([response.data], { type: 'application/pdf' }));
                            const link = document.createElement('a');
                            link.href = url;
                            link.setAttribute('download', `Allotment - ${allotment?.invoice || id}.pdf`);
                            document.body.appendChild(link);
                            link.click();
                            link.remove();
                            window.URL.revokeObjectURL(url);
                        } catch (err) {
                            onError('Failed to download PDF');
                        }
                    }}
                    title="Download Allotment PDF"
                >
                    <FileText className="size-4" aria-hidden="true" />Download PDF
                </Button>
                {allotment && allotment.allotment_details && allotment.allotment_details.length > 0 && (
                    <Button variant="outline" size="sm"
                        onClick={onShowTransferLetter}
                        title="Generate Transfer Letter"
                    >
                        <FileText className="size-4" aria-hidden="true" />Transfer Letter
                    </Button>
                )}
                <Button variant="outline" size="sm"
                    onClick={() => {
                        sessionStorage.setItem('allotmentListFilters', JSON.stringify({ returnTo: 'list', timestamp: new Date().getTime() }));
                        navigate('/allotments');
                    }}
                >
                    <ArrowLeft className="size-4" aria-hidden="true" />Back
                </Button>
            </div>
        </div>

    );
}
