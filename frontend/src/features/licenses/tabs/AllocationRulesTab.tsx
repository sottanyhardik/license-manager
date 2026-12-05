import { Layers3 } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";

export default function AllocationRulesTab({ licenseId }: { licenseId: number }) {
    const navigate = useNavigate();
    return (
        <section className="space-y-3" aria-label="Allocation rules">
            <div className="rounded-md border bg-card p-3">
                <h3 className="text-sm font-semibold">Allocation configuration</h3>
                <p className="mt-1 text-sm text-muted-foreground">
                    Generic allocation configurations are versioned on the backend and simulated before publication.
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                    <Button type="button" variant="outline" size="sm" onClick={() => navigate(`/planning?license_id=${licenseId}&view=allocation`)}>
                        <Layers3 className="size-4" aria-hidden="true" />
                        Open Planning allocation designer
                    </Button>
                </div>
            </div>
        </section>
    );
}
