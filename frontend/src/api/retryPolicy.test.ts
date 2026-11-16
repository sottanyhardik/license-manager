import { describe, expect, it } from "vitest";
import { AxiosHeaders } from "axios";
import {
  MAX_RETRY_AFTER_MS,
  queryRetryDelay,
  retryAfterMs,
  shouldRetryQuery,
} from "./retryPolicy";
import { queryClient } from "./queryClient";

const httpError = (status: number, headers: Record<string, string> = {}) => ({
  response: { status, headers },
});

describe("shouldRetryQuery", () => {
  it("retries a network error (no response) once", () => {
    expect(shouldRetryQuery(0, new Error("Network Error"))).toBe(true);
    expect(shouldRetryQuery(1, new Error("Network Error"))).toBe(false);
  });

  it.each([400, 401, 403, 404, 409])("never retries %i", (status) => {
    expect(shouldRetryQuery(0, httpError(status))).toBe(false);
  });

  it.each([500, 502, 503, 504])("does not stack a query retry on axios' 5xx retries (%i)", (status) => {
    expect(shouldRetryQuery(0, httpError(status))).toBe(false);
  });

  it("retries 408 once", () => {
    expect(shouldRetryQuery(0, httpError(408))).toBe(true);
    expect(shouldRetryQuery(1, httpError(408))).toBe(false);
  });

  it("retries 429 once when Retry-After is within the cap or absent", () => {
    expect(shouldRetryQuery(0, httpError(429, { "retry-after": "5" }))).toBe(true);
    expect(shouldRetryQuery(0, httpError(429))).toBe(true);
    expect(shouldRetryQuery(1, httpError(429, { "retry-after": "5" }))).toBe(false);
  });

  it("gives up on 429 when the server asks to wait longer than the cap", () => {
    const seconds = String(MAX_RETRY_AFTER_MS / 1000 + 1);
    expect(shouldRetryQuery(0, httpError(429, { "retry-after": seconds }))).toBe(false);
  });
});

describe("retryAfterMs", () => {
  it("parses delta-seconds from a plain header record", () => {
    expect(retryAfterMs(httpError(429, { "retry-after": "12" }))).toBe(12_000);
  });

  it("parses delta-seconds from AxiosHeaders", () => {
    const headers = new AxiosHeaders({ "Retry-After": "3" });
    expect(retryAfterMs({ response: { status: 429, headers } })).toBe(3_000);
  });

  it("parses an HTTP-date relative to now", () => {
    const now = Date.parse("2026-11-16T10:00:00Z");
    const err = httpError(429, { "retry-after": "Mon, 16 Nov 2026 10:00:07 GMT" });
    expect(retryAfterMs(err, now)).toBe(7_000);
  });

  it("returns undefined when absent or unparseable", () => {
    expect(retryAfterMs(httpError(429))).toBeUndefined();
    expect(retryAfterMs(httpError(429, { "retry-after": "soon" }))).toBeUndefined();
    expect(retryAfterMs(new Error("x"))).toBeUndefined();
  });
});

describe("queryRetryDelay", () => {
  it("honours Retry-After on 429", () => {
    expect(queryRetryDelay(0, httpError(429, { "retry-after": "8" }))).toBe(8_000);
  });

  it("uses exponential backoff otherwise", () => {
    expect(queryRetryDelay(0, new Error("x"))).toBe(1_000);
    expect(queryRetryDelay(1, httpError(408))).toBe(2_000);
    expect(queryRetryDelay(10, httpError(429))).toBe(30_000);
  });
});

describe("queryClient defaults", () => {
  it("wires the bounded retry policy and keeps staleTime", () => {
    const q = queryClient.getDefaultOptions().queries!;
    expect(q.retry).toBe(shouldRetryQuery);
    expect(q.retryDelay).toBe(queryRetryDelay);
    expect(q.staleTime).toBe(30_000);
  });
});
