import type { ReactNode } from "react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useUnsavedChanges } from "@/hooks/useUnsavedChanges";
import { cn } from "@/lib/utils";

interface Props {
    open: boolean;
    title: string;
    description?: string;
    /** Unsaved edits: Esc, overlay click and the X ask before discarding; the tab warns on reload. */
    dirty?: boolean;
    onClose: () => void;
    className?: string;
    /** Receives the guarded close so in-form Cancel buttons get the same confirmation. */
    children: ReactNode | ((requestClose: () => void) => ReactNode);
}

/** Create/edit drawer for a workspace (ui/sheet + the shared unsaved-changes guard). Full width on mobile. */
export default function RecordDrawer({ open, title, description, dirty = false, onClose, className, children }: Props) {
    const guardClose = useUnsavedChanges(dirty);
    const requestClose = () => void guardClose(onClose);
    return (
        <Sheet open={open} onOpenChange={(next) => { if (!next) requestClose(); }}>
            <SheetContent {...(description ? {} : { "aria-describedby": undefined })} className={cn("w-full overflow-y-auto sm:max-w-3xl", className)}>
                <SheetHeader>
                    <SheetTitle>{title}</SheetTitle>
                    {description && <SheetDescription>{description}</SheetDescription>}
                </SheetHeader>
                {typeof children === "function" ? children(requestClose) : children}
            </SheetContent>
        </Sheet>
    );
}
