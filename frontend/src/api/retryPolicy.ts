/**
 * TanStack Query retry policy.
 *
 * Why this exists (throttle root cause, 2026-11-16):
 * - The previous default `retry: 1` retried EVERY failed query, including
 *   HTTP 429 from DRF throttling, after a fixed ~1 s, ignoring `Retry-After`.
 *   A throttled page therefore re-sent its whole burst one second later and
 *   stayed throttled.
 * - The axios interceptor (`api/axios.js`) already retries replay-safe 5xx
 *   requests twice with backoff. Retrying 5xx again here multiplied one
 *   failing GET into up to 6 requests.
 * - Retrying 4xx (400/401/403/404) can never succeed and only adds load
 *   (401 refresh is handled by the axios interceptor).
 *
 * Policy: at most one query-level retry, only for network errors, 408 and
 * 429. A 429 waits for the server's `Retry-After` (capped); if the server asks
 * for longer than the cap, the query fails instead of retrying.
 */

export const MAX_QUERY_RETRIES = 1;
export const MAX_RETRY_AFTER_MS = 60_000;
const BASE_DELAY_MS = 1_000;
const MAX_BACKOFF_MS = 30_000;

interface HttpErrorLike {
  response?: {
    status?: number;
    headers?: Record<string, unknown> | { get?: (name: string) => unknown };
  };
}

function responseOf(error: unknown): HttpErrorLike["response"] | undefined {
  if (error && typeof error === "object" && "response" in error) {
    return (error as HttpErrorLike).response;
  }
  return undefined;
}

export function httpStatusOf(error: unknown): number | undefined {
  const status = responseOf(error)?.status;
  return typeof status === "number" ? status : undefined;
}

function headerValue(error: unknown, name: string): unknown {
  const headers = responseOf(error)?.headers;
  if (!headers) return undefined;
  const getter = (headers as { get?: (n: string) => unknown }).get;
  if (typeof getter === "function") {
    const value = getter.call(headers, name);
    if (value !== undefined && value !== null) return value;
  }
  const record = headers as Record<string, unknown>;
  return record[name.toLowerCase()] ?? record[name];
}

/**
 * Milliseconds requested by a `Retry-After` header (delta-seconds or
 * HTTP-date), or undefined when absent/unparseable.
 */
export function retryAfterMs(error: unknown, now: number = Date.now()): number | undefined {
  const raw = headerValue(error, "Retry-After");
  if (raw === undefined || raw === null || raw === "") return undefined;
  const text = String(raw).trim();
  if (/^\d+(\.\d+)?$/.test(text)) return Math.ceil(Number(text) * 1000);
  const date = Date.parse(text);
  if (Number.isNaN(date)) return undefined;
  return Math.max(0, date - now);
}

export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (failureCount >= MAX_QUERY_RETRIES) return false;
  const status = httpStatusOf(error);
  if (status === undefined) return true; // network error / no response
  if (status === 429) {
    const wait = retryAfterMs(error);
    return wait === undefined || wait <= MAX_RETRY_AFTER_MS;
  }
  return status === 408;
}

export function queryRetryDelay(attemptIndex: number, error: unknown): number {
  const wait = httpStatusOf(error) === 429 ? retryAfterMs(error) : undefined;
  if (wait !== undefined) return Math.min(wait, MAX_RETRY_AFTER_MS);
  return Math.min(BASE_DELAY_MS * 2 ** attemptIndex, MAX_BACKOFF_MS);
}
