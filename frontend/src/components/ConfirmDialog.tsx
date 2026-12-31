import { useEffect, useRef } from "react";
import { AlertTriangle, CheckCircle, Info, XOctagon } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";

// Severity → icon, icon container classes, confirm button classes
const SEVERITY_CONFIG = {
    danger: {
        Icon: XOctagon,
        iconCls: "bg-destructive/10 text-destructive",
        confirmCls: "bg-destructive text-destructive-foreground hover:bg-destructive/90",
    },
    warning: {
        Icon: AlertTriangle,
        iconCls: "bg-warning/10 text-warning",
        confirmCls: "bg-warning text-white hover:bg-warning/90 dark:text-background",
    },
    info: {
        Icon: Info,
        iconCls: "bg-info/10 text-info",
        confirmCls: "bg-primary text-primary-foreground hover:bg-primary/90",
    },
    success: {
        Icon: CheckCircle,
        iconCls: "bg-success/10 text-success",
        confirmCls: "bg-success text-white hover:bg-success/90 dark:text-background",
    },
} as const;

type Severity = keyof typeof SEVERITY_CONFIG;

interface ConfirmDialogProps {
    show: boolean;
    title?: string;
    message?: string;
    /** One of "danger" | "warning" | "info" | "success"; falls back to "warning" */
    severity?: Severity | string;
    confirmText?: string;
    cancelText?: string;
    onConfirm: () => void;
    onCancel: () => void;
    showCancelButton?: boolean;
    /** Override CSS classes for the confirm button */
    confirmButtonClassName?: string;
    /** Override CSS classes for the cancel button */
    cancelButtonClassName?: string;
}

export const ConfirmDialog = ({
    show,
    title = "Confirm Action",
    message = "Are you sure you want to proceed?",
    severity = "warning",
    confirmText = "Confirm",
    cancelText = "Cancel",
    onConfirm,
    onCancel,
    showCancelButton = true,
    confirmButtonClassName = "",
    cancelButtonClassName = "",
}: ConfirmDialogProps) => {
    const confirmButtonRef = useRef<HTMLButtonElement>(null);
    const cfg = SEVERITY_CONFIG[severity as Severity] ?? SEVERITY_CONFIG.warning;
    const { Icon } = cfg;

    // Enter = confirm (kept from the previous implementation) when focus is not on a button; a focused
    // button already activates itself on Enter, so handling it here too would fire onConfirm twice.
    useEffect(() => {
        if (!show) return;
        const handler = (e: KeyboardEvent) => {
            if (e.key !== "Enter" || e.defaultPrevented) return;
            if ((e.target as HTMLElement | null)?.closest("button")) return;
            onConfirm();
        };
        document.addEventListener("keydown", handler);
        return () => document.removeEventListener("keydown", handler);
    }, [show, onConfirm]);

    // Radix Dialog supplies the focus trap, focus restoration, Escape, scroll lock and portal.
    return (
        <Dialog open={show} onOpenChange={(open) => { if (!open) onCancel(); }}>
            <DialogContent
                role="alertdialog"
                showCloseButton={false}
                className="z-[1061] max-w-[420px] gap-0 overflow-hidden p-0"
                onOpenAutoFocus={(e) => { e.preventDefault(); confirmButtonRef.current?.focus(); }}
            >
                <div className="flex items-start gap-4 px-6 py-6">
                    <span className={cn("flex size-11 shrink-0 items-center justify-center rounded-lg", cfg.iconCls)}>
                        <Icon className="size-6" strokeWidth={1.75} aria-hidden="true" />
                    </span>
                    <div className="min-w-0 flex-1">
                        <DialogTitle className="mb-2 text-base leading-tight text-foreground">{title}</DialogTitle>
                        <DialogDescription className="whitespace-pre-line text-sm">{message}</DialogDescription>
                    </div>
                </div>
                <DialogFooter className="items-center gap-3 border-t border-border/60 bg-muted/30 px-6 py-4 sm:flex-row">
                    {showCancelButton && (
                        <Button type="button" variant="outline" onClick={onCancel} className={cn("min-w-[88px]", cancelButtonClassName)}>
                            {cancelText}
                        </Button>
                    )}
                    <Button ref={confirmButtonRef} type="button" onClick={onConfirm} className={cn("min-w-[88px] font-semibold", confirmButtonClassName || cfg.confirmCls)}>
                        {confirmText}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
};

export default ConfirmDialog;
