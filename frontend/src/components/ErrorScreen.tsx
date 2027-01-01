import { Link } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import type { LucideIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ErrorState, type ErrorStateProps } from "@/components/ui/error-state";

interface ErrorScreenProps {
    /** Large faded code, e.g. "404" / "500". Optional. */
    code?: string;
    icon: LucideIcon;
    /** Visual tone of the icon chip. */
    tone?: ErrorStateProps["tone"];
    title: string;
    description: string;
    /** Primary action. */
    action: { to: string; label: string; icon?: LucideIcon };
    /** Optional secondary action rendered to the left of the primary one. */
    secondary?: React.ReactNode;
}

/** Full-page error route: centres a shared ErrorState. */
export default function ErrorScreen({
    code,
    icon,
    tone = "muted",
    title,
    description,
    action,
    secondary,
}: ErrorScreenProps) {
    const reduce = useReducedMotion();
    const ActionIcon = action.icon;

    return (
        <div className="flex min-h-screen items-center justify-center bg-background px-6">
            <motion.div
                className="w-full max-w-md"
                initial={reduce ? false : { opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            >
                <ErrorState headingAs="h1" code={code} icon={icon} tone={tone} title={title} message={description}>
                    {secondary}
                    <Button asChild>
                        <Link to={action.to}>
                            {ActionIcon && <ActionIcon className="size-4" />}
                            {action.label}
                        </Link>
                    </Button>
                </ErrorState>
            </motion.div>
        </div>
    );
}
