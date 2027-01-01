import { useState } from "react";
import { useParsingStatus } from "../context/ParsingStatusContext";
import { usePageTitle } from "../hooks/usePageTitle";
import AppHeader from "../components/AppHeader";
import AppSidebar from "../components/AppSidebar";
import TaskFAB from "../components/TaskFAB";
import ParsingStatusDisplay from "../components/ParsingStatusDisplay";

export default function AdminLayout({ children }) {
    const { parsingStatus } = useParsingStatus();
    const [isInIframe] = useState(() => {
        if (typeof window === "undefined") return false;
        try { return window.self !== window.top; } catch { return true; }
    });
    usePageTitle();

    return (
        <div className="app-shell app-shell--admin flex min-h-screen flex-col bg-background">
            <a
                href="#main-content"
                className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[2000] focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-sm focus:text-primary-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2"
            >
                Skip to main content
            </a>
            {!isInIframe && <AppHeader />}

            <div className="flex min-h-0 flex-1">
            {!isInIframe && <AppSidebar />}
            <main id="main-content" className="app-shell__main min-w-0 flex-1 overflow-y-auto" tabIndex={-1}>
                <div
                    className={[
                        "app-shell__content app-shell__content--admin page-enter mx-auto w-full max-w-[100%]",
                        isInIframe ? "px-5 py-4" : "container-fluid pb-20", // pb-20 clears the fixed TaskFAB
                    ].join(" ")}
                >
                    {/* ARIA live region for form validation announcements */}
                    <div
                        id="form-announcements"
                        role="status"
                        aria-live="polite"
                        aria-atomic="true"
                        className="visually-hidden"
                    />
                    {children}
                </div>
            </main>
            </div>

            {/* Status strip only while a background parse is running; create actions live on each list page and in the command palette. */}
            {!isInIframe && parsingStatus && (
                <footer
                    className="sticky bottom-0 z-40 border-t border-border bg-card px-4 py-2"
                    aria-label="Background task status"
                >
                    <ParsingStatusDisplay />
                </footer>
            )}

            {!isInIframe && <TaskFAB bottomOffset={parsingStatus ? 64 : 16} />}
        </div>
    );
}
