/*
 * Telemetry Analytics data. In demo mode it returns clearly labelled made-up
 * data (source: "demo"), never anything presented as real lab readings.
 */
import { IS_DEMO, apiRequest } from "./api";
import { demoTelemetrySeries, demoUsage } from "./demoAnalytics";

export async function fetchTelemetrySeries({ metric, from, to, bucketMinutes, signal } = {}) {
  if (IS_DEMO) return demoTelemetrySeries(metric, from.getTime(), to.getTime(), bucketMinutes);
  const q = new URLSearchParams({ metric, from: from.toISOString(), to: to.toISOString(), bucket_minutes: String(bucketMinutes) });
  return apiRequest(`/analytics/telemetry?${q}`, { signal });
}

export async function fetchUsage({ from, to, signal } = {}) {
  if (IS_DEMO) return demoUsage(from.getTime(), to.getTime());
  const q = new URLSearchParams({ from: from.toISOString(), to: to.toISOString() });
  return apiRequest(`/analytics/usage?${q}`, { signal });
}
