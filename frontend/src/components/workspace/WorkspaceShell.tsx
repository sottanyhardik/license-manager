import type { ComponentProps, ReactNode } from "react";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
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
export default function WorkspaceShell({ tabs, activeTab, onTabChange, children, ...header }: Props) {
    const shown = tabs?.filter((t) => t.visible !== false) ?? [];
    return (
        <div className="min-h-screen bg-background">
            <WorkspaceHeader {...header} />
            {shown.length > 1 && (
                <Tabs value={activeTab} onValueChange={onTabChange} className="mb-4">
                    <TabsList>{shown.map((t) => <TabsTrigger key={t.id} value={t.id}>{t.label}</TabsTrigger>)}</TabsList>
                </Tabs>
            )}
            {children}
        </div>
    );
}
