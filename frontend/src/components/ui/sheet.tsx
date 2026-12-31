import * as React from "react";
import * as SheetPrimitive from "@radix-ui/react-dialog";
import { XIcon } from "lucide-react";

import { cn } from "@/lib/utils";

// Side drawer for contextual create/edit/view workflows. Built on the Radix dialog
// (focus trap, Escape and scroll lock come from Radix), same z-layers as Dialog. Radix only returns focus to a
// <SheetTrigger>; these drawers are opened by state/URL, so SheetContent restores focus to the opener itself.
// Always render a SheetTitle: it is the dialog's accessible name.

const Sheet = SheetPrimitive.Root;
const SheetTrigger = SheetPrimitive.Trigger;
const SheetClose = SheetPrimitive.Close;

const SIDE_CLASSES = {
    right: "inset-y-0 right-0 h-full w-full sm:max-w-xl border-l data-[state=open]:slide-in-from-right data-[state=closed]:slide-out-to-right",
    left: "inset-y-0 left-0 h-full w-full sm:max-w-xl border-r data-[state=open]:slide-in-from-left data-[state=closed]:slide-out-to-left",
    bottom: "inset-x-0 bottom-0 max-h-[90vh] w-full border-t data-[state=open]:slide-in-from-bottom data-[state=closed]:slide-out-to-bottom",
} as const;

/**
 * Mounts only while the drawer is open, so its first render sees the element that had focus when the drawer opened
 * (the opener), before Radix moves focus inside. Stored in `target` for SheetContent's close handler.
 */
function RememberOpener({ target }: { target: React.MutableRefObject<Element | null> }) {
    React.useState(() => { target.current = document.activeElement; });
    return null;
}

function SheetContent({
    className,
    children,
    side = "right",
    showCloseButton = true,
    onOpenAutoFocus,
    onCloseAutoFocus,
    ...props
}: React.ComponentProps<typeof SheetPrimitive.Content> & {
    side?: keyof typeof SIDE_CLASSES;
    showCloseButton?: boolean;
}) {
    const opener = React.useRef<Element | null>(null);
    const panel = React.useRef<HTMLDivElement>(null);

    return (
        <SheetPrimitive.Portal>
            <SheetPrimitive.Overlay
                data-slot="sheet-overlay"
                className="fixed inset-0 z-[1050] bg-black/50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0"
            />
            <SheetPrimitive.Content
                ref={panel}
                data-slot="sheet-content"
                className={cn(
                    "fixed z-[1051] flex flex-col gap-4 overflow-y-auto border-border bg-card p-6 shadow-lg",
                    "data-[state=open]:animate-in data-[state=closed]:animate-out duration-200",
                    SIDE_CLASSES[side],
                    "outline-none",
                    className
                )}
                // Drawer forms often render after it opens (metadata, roles), so start on the panel itself:
                // the title is announced and the first Tab reaches the first field instead of Close/Submit.
                onOpenAutoFocus={(event) => {
                    onOpenAutoFocus?.(event);
                    if (!event.defaultPrevented) { event.preventDefault(); panel.current?.focus(); }
                }}
                onCloseAutoFocus={(event) => {
                    onCloseAutoFocus?.(event);
                    if (event.defaultPrevented) return;
                    const el = opener.current;
                    if (el instanceof HTMLElement && el.isConnected && el !== document.body) { event.preventDefault(); el.focus(); }
                }}
                {...props}
            >
                <RememberOpener target={opener} />
                {children}
                {showCloseButton && (
                    <SheetPrimitive.Close className="absolute right-4 top-4 flex size-8 items-center justify-center rounded-sm opacity-60 transition-opacity hover:opacity-100 focus:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40 cursor-pointer">
                        <XIcon className="size-4" aria-hidden="true" />
                        <span className="sr-only">Close</span>
                    </SheetPrimitive.Close>
                )}
            </SheetPrimitive.Content>
        </SheetPrimitive.Portal>
    );
}

function SheetHeader({ className, ...props }: React.ComponentProps<"div">) {
    return <div data-slot="sheet-header" className={cn("flex flex-col gap-1.5 pr-8 text-left", className)} {...props} />;
}

function SheetFooter({ className, ...props }: React.ComponentProps<"div">) {
    return (
        <div
            data-slot="sheet-footer"
            className={cn("mt-auto flex flex-col-reverse gap-2 sm:flex-row sm:justify-end", className)}
            {...props}
        />
    );
}

function SheetTitle({ className, ...props }: React.ComponentProps<typeof SheetPrimitive.Title>) {
    return <SheetPrimitive.Title data-slot="sheet-title" className={cn("text-base font-semibold tracking-tight", className)} {...props} />;
}

function SheetDescription({ className, ...props }: React.ComponentProps<typeof SheetPrimitive.Description>) {
    return <SheetPrimitive.Description data-slot="sheet-description" className={cn("text-sm text-muted-foreground", className)} {...props} />;
}

export { Sheet, SheetTrigger, SheetClose, SheetContent, SheetHeader, SheetFooter, SheetTitle, SheetDescription };
