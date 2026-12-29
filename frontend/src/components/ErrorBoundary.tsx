import React from 'react';

interface ErrorBoundaryState { hasError: boolean; error: Error | null }
interface ErrorBoundaryProps {
    children: React.ReactNode;
    /** When this value changes (e.g. the route path) a caught error is cleared so the new page can render. */
    resetKey?: unknown;
}

class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
    constructor(props: ErrorBoundaryProps) {
        super(props);
        this.state = { hasError: false, error: null };
    }

    static getDerivedStateFromError(error: Error): ErrorBoundaryState {
        return { hasError: true, error };
    }

    componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
        console.error('Error caught by boundary:', error, errorInfo);
    }

    componentDidUpdate(prevProps: ErrorBoundaryProps) {
        if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) {
            this.setState({ hasError: false, error: null });
        }
    }

    render() {
        if (this.state.hasError) {
            return (
                <div role="alert" className="m-6 rounded-md border border-red-200 bg-red-50 p-4 text-red-800">
                    <h4 className="text-base font-semibold">Something went wrong</h4>
                    <p className="mt-1 text-sm">This page failed to load. You can try again, open another page, or contact support.</p>
                    <button
                        type="button"
                        className="mt-3 rounded-md border border-red-300 bg-white px-3 py-1.5 text-sm font-medium hover:bg-red-100"
                        onClick={() => this.setState({ hasError: false, error: null })}
                    >
                        Try again
                    </button>
                </div>
            );
        }
        return this.props.children;
    }
}

export default ErrorBoundary;
