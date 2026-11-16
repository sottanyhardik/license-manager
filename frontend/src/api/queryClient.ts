import { QueryClient } from '@tanstack/react-query'
import { queryRetryDelay, shouldRetryQuery } from './retryPolicy'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000, // 30 s — balanced for compliance data
      // Bounded, status-aware retry: no retry storms on 429/4xx/5xx.
      // See ./retryPolicy.ts for the rationale.
      retry: shouldRetryQuery,
      retryDelay: queryRetryDelay,
    },
  },
})
