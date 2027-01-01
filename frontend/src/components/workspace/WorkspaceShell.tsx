import type { ComponentProps, ReactNode } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import WorkspaceHeader from "./WorkspaceHeader";

export interface WorkspaceTab { id: string; label: string; visible?: boolean }

type Props = ComponentProps<typeof WorkspaceHeader> & {
    /** Contextual tabs only; hidden tabs (visible === false, e.g. by role) are dropped. Content is the caller's `children`. */
    tabs?: WorkspaceTab[];
    activeTab?: string;
    onTabChange?: (id: string) => void;
    children: ReactNode;
};

/** Header + optional tab strip + content, for screens that are mounted unchanged under a module header. */
export default function WorkspaceShell({ tabs, activeTab, onTabChange, children, ...header_ }: Props) {
    const shown = tabs?.filter((t) => t.visible !== false) ?? [];
    const header = <WorkspaceHeader {...header_} />;
    return (
        <div className="min-h-screen bg-background">
            {header}
            {shown.length > 1 && activeTab ? (
                // The content IS the active tab's panel: without a TabsContent the active trigger's aria-controls points at
                // nothing (axe aria-valid-attr-value). tabIndex -1 keeps the panel out of the tab order; it holds its own controls.
                <Tabs value={activeTab} onValueChange={onTabChange}>
                    <TabsList className="mb-4">{shown.map((t) => <TabsTrigger key={t.id} value={t.id}>{t.label}</TabsTrigger>)}</TabsList>
                    <TabsContent value={activeTab} tabIndex={-1} className="mt-0">{children}</TabsContent>
                </Tabs>
            ) : (
                <>
                    {shown.length > 1 && (
                        <Tabs value={activeTab} onValueChange={onTabChange} className="mb-4">
                            <TabsList>{shown.map((t) => <TabsTrigger key={t.id} value={t.id} aria-controls={undefined}>{t.label}</TabsTrigger>)}</TabsList>
                        </Tabs>
                    )}
                    {children}
                </>
            )}
        </div>
    );
}
