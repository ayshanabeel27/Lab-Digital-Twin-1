/*
 * Data access used by the pages. In "live" mode these call the Flask API
 * (endpoints from the project spec, section 17); in "demo" mode they return
 * the clearly labelled demonstration data.
 */
import { IS_DEMO, apiRequest } from "./api";
import { demoAlerts, demoComputers, demoEnvironmentHistory, demoPredictions } from "./demoData";
import { demoPowerValidation } from "./demoEnergy";

export async function fetchComputers({ signal } = {}) {
  if (IS_DEMO) return demoComputers();
  const data = await apiRequest("/computers", { signal });
  return data?.computers ?? data ?? [];
}

export async function fetchAlerts({ signal } = {}) {
  if (IS_DEMO) return demoAlerts();
  const data = await apiRequest("/alerts", { signal });
  return data?.alerts ?? data ?? [];
}

/** Latest DHT22 reading, or null when no sensor data exists. */
export async function fetchEnvironment({ signal } = {}) {
  if (IS_DEMO) return null; // no sensor is connected; nothing is invented
  return apiRequest("/environment", { signal });
}

/** Latest meter readings, or null when no meter data exists. */
export async function fetchEnergy({ signal } = {}) {
  if (IS_DEMO) return null;
  return apiRequest("/energy", { signal });
}

/** Measured vs estimated power of a metered PC over the last `hours`. */
export async function fetchPowerValidation(computerId, hours, { signal } = {}) {
  if (IS_DEMO) return demoPowerValidation(computerId, hours);
  const to = new Date();
  const from = new Date(to - hours * 3600 * 1000);
  const query = new URLSearchParams({ computer_id: computerId, from: from.toISOString(), to: to.toISOString() });
  return apiRequest(`/analytics/telemetry-validation?${query}`, { signal });
}

export async function fetchLabSnapshot({ signal } = {}) {
  const [computers, alerts, environment, energy] = await Promise.all([
    fetchComputers({ signal }),
    fetchAlerts({ signal }),
    fetchEnvironment({ signal }).catch(() => null),
    fetchEnergy({ signal }).catch(() => null),
  ]);
  return { computers, alerts, environment, energy };
}

export async function acknowledgeAlert(alertId) {
  if (IS_DEMO) throw new Error("Acknowledging needs the backend.");
  return apiRequest(`/alerts/${alertId}/acknowledge`, { method: "POST" });
}

export async function fetchAlertEmailSettings() {
  return apiRequest("/settings/alert-emails");
}

export async function saveAlertEmailRecipients(recipients) {
  return apiRequest("/settings/alert-emails", { method: "PUT", body: { recipients } });
}

export async function sendTestAlertEmail() {
  return apiRequest("/settings/alert-emails/test", { method: "POST" });
}

/** DHT22 history for a time range; bucketMinutes averages longer ranges on the server. */
export async function fetchEnvironmentHistory({ from, to, bucketMinutes, signal } = {}) {
  if (IS_DEMO) return demoEnvironmentHistory(+from, +to, bucketMinutes);
  const q = new URLSearchParams({ from: from.toISOString(), to: to.toISOString() });
  if (bucketMinutes) q.set("bucket_minutes", String(bucketMinutes));
  return apiRequest(`/environment/history?${q}`, { signal });
}

/** Latest health-risk assessment per PC (from the backend's AI engine). */
export async function fetchPredictions({ signal } = {}) {
  if (IS_DEMO) return { predictions: demoPredictions(), source: "demo" };
  return apiRequest("/predictions", { signal });
}

export async function runPredictions() {
  return apiRequest("/predictions/run", { method: "POST" });
}
