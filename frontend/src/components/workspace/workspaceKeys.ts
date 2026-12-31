/** Query-key roots a workspace invalidates after a write. Extend per module; keep existing roots so current queries still match. */
export const workspaceKeys = {
    trades: [["entity-list", "trades"], ["trade-view"]] as const,
};
