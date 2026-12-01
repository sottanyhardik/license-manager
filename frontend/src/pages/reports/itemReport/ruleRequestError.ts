export function ruleRequestError(error: unknown): string {
    const message = (error as { response?: { data?: { rule?: unknown } } })?.response?.data?.rule;
    return typeof message === "string" ? message : "";
}
