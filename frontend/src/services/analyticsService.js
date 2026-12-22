/*
 * Telemetry Analytics data. In demo mode it returns clearly labelled made-up
 * data (source: "demo"), never anything presented as real lab readings.
 */
import { IS_DEMO, apiRequest } from "./api";
import { demoEvents, demoReport, demoRiskDrivers, demoRiskHistory, demoSimulation, demoTelemetrySeries, demoUsage } from "./demoAnalytics";
import { demoAlerts } from "./demoData";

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

export async function fetchReport({ from, to, period, signal } = {}) {
  if (IS_DEMO) return demoReport(from.getTime(), to.getTime(), period);
  const q = new URLSearchParams({ from: from.toISOString(), to: to.toISOString(), period });
  return apiRequest(`/analytics/report?${q}`, { signal });
}

export async function fetchEvents({ from, to, computerId, signal } = {}) {
  if (IS_DEMO) return demoEvents(from.getTime(), to.getTime(), computerId);
  const q = new URLSearchParams({ from: from.toISOString(), to: to.toISOString(), limit: "500" });
  if (computerId) q.set("computer_id", computerId);
  return apiRequest(`/analytics/events?${q}`, { signal });
}

/** Every alert (open, acknowledged and resolved) in the window, newest first. */
export async function fetchAlertHistory({ from, to, signal } = {}) {
  const inWindow = (a) => new Date(a.timestamp) >= from && new Date(a.timestamp) < to;
  if (IS_DEMO) return { alerts: demoAlerts(to.getTime()).filter(inWindow), source: "demo" };
  const data = await apiRequest("/alerts?status=all&limit=1000", { signal });
  return { alerts: (data?.alerts ?? []).filter(inWindow) };
}

export async function runSimulation(body) {
  if (IS_DEMO) return demoSimulation(body);
  return apiRequest("/simulation/run", { method: "POST", body });
}

export async function fetchSimulationHistory({ signal } = {}) {
  if (IS_DEMO) return { runs: [], source: "demo" };
  return apiRequest("/simulation/history", { signal });
}

export async function fetchSimulationRun(id) {
  return apiRequest(`/simulation/${id}`);
}

/** What drove the AI health-risk scores across the lab in the window. */
export async function fetchRiskDrivers({ from, to, signal } = {}) {
  if (IS_DEMO) return demoRiskDrivers(from.getTime(), to.getTime());
  const q = new URLSearchParams({ from: from.toISOString(), to: to.toISOString() });
  return apiRequest(`/analytics/risk-drivers?${q}`, { signal });
}

/** One PC's AI health-risk scores over time, oldest first. */
export async function fetchRiskHistory({ computerId, from, to, signal } = {}) {
  if (IS_DEMO) return demoRiskHistory(computerId, from.getTime(), to.getTime());
  const q = new URLSearchParams({ computer_id: computerId, from: from.toISOString(), to: to.toISOString() });
  return apiRequest(`/analytics/risk-history?${q}`, { signal });
}
