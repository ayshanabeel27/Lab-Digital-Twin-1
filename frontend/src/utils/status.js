/*
 * One place that turns a computer's separate status dimensions into what the
 * UI shows. Health colour and power/usage state are deliberately separate:
 * a sleeping or logged-out PC is not a failed PC, and an unreachable PC is
 * "unreachable", never "shut down" or "failed".
 */

export const HEALTH_COLORS = {
  healthy: "#22a06b",
  warning: "#e2b203",
  critical: "#e34935",
  unavailable: "#8c96a3", // offline / unreachable / unknown
};

export const STATE_COLORS = {
  sleep: "#6e5dc6",
  idle: "#2f7fd8",
  locked: "#5b6b7f",
  logged_out: "#8590a2",
};

export const NOT_REGISTERED_COLOR = "#3a414b";

/** Seconds without a heartbeat before the UI treats a PC as unreachable. */
export const HEARTBEAT_TIMEOUT_S = 90;
/** Seconds after which any reading is shown with a stale warning. */
export const STALE_AFTER_S = 120;

export function secondsSince(iso, now = Date.now()) {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isNaN(t) ? null : Math.max(0, (now - t) / 1000);
}

export function isStale(iso, now = Date.now(), limit = STALE_AFTER_S) {
  const s = secondsSince(iso, now);
  return s === null || s > limit;
}

/**
 * Connectivity as the UI should show it. If the backend says "online" but the
 * last heartbeat is older than the timeout, the PC is shown as unreachable.
 */
export function effectiveConnectivity(computer, now = Date.now()) {
  const st = computer?.status;
  if (!st) return "unknown";
  if (st.power_state === "sleep") return "sleep";
  const age = secondsSince(st.last_heartbeat, now);
  if (age === null) return "unknown";
  if (age > HEARTBEAT_TIMEOUT_S) return "unreachable";
  return st.connectivity_status === "online" ? "online" : "unreachable";
}

/**
 * Main colour key for a PC: healthy | warning | critical | unavailable.
 * Sleeping PCs keep their last health colour (the sleep state is shown by a
 * separate indicator), unreachable/unknown PCs are grey.
 */
export function healthKey(computer, now = Date.now()) {
  const conn = effectiveConnectivity(computer, now);
  if (conn === "unreachable" || conn === "unknown") return "unavailable";
  const level = computer?.health?.level;
  if (level === "healthy" || level === "warning" || level === "critical") return level;
  return "unavailable";
}

export function healthColor(computer, now = Date.now()) {
  return HEALTH_COLORS[healthKey(computer, now)];
}

/** Secondary indicator: sleep, idle, locked, logged out — or null. */
export function stateIndicator(computer, now = Date.now()) {
  const st = computer?.status;
  const conn = effectiveConnectivity(computer, now);
  if (conn === "sleep") return "sleep";
  if (conn !== "online" || !st) return null;
  if (st.session_status === "logged_out") return "logged_out";
  if (st.session_status === "locked") return "locked";
  if (st.usage_status === "idle") return "idle";
  return null;
}

export const LABELS = {
  healthy: "Healthy",
  warning: "Warning",
  critical: "Critical",
  unavailable: "Unavailable",
  unknown: "Unknown",
  online: "Online",
  unreachable: "Unreachable",
  offline: "Offline",
  sleep: "Sleeping",
  awake: "Awake",
  waking: "Waking",
  shutdown: "Shut down (reported)",
  logged_in: "Logged in",
  logged_out: "Logged out",
  locked: "Locked",
  unlocked: "Unlocked",
  active: "Active",
  idle: "Idle",
};

export function label(value) {
  if (value === null || value === undefined || value === "") return "Unknown";
  return LABELS[value] ?? String(value);
}

export function formatValue(value, unit, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return null;
  const n = typeof value === "number" ? value.toFixed(digits) : value;
  return unit ? `${n} ${unit}` : String(n);
}

export function formatAge(iso, now = Date.now()) {
  const s = secondsSince(iso, now);
  if (s === null) return "never";
  if (s < 60) return `${Math.round(s)} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

export function formatTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString();
}

/** Counts for the overview cards. */
export function summarize(computers, now = Date.now()) {
  const c = {
    total: computers.length,
    active: 0,
    idle: 0,
    logged_out: 0,
    locked: 0,
    sleep: 0,
    unreachable: 0,
    warning: 0,
    critical: 0,
    healthy: 0,
  };
  for (const pc of computers) {
    const conn = effectiveConnectivity(pc, now);
    const st = pc.status ?? {};
    if (conn === "sleep") c.sleep += 1;
    else if (conn !== "online") c.unreachable += 1;
    else if (st.session_status === "logged_out") c.logged_out += 1;
    else if (st.session_status === "locked") c.locked += 1;
    else if (st.usage_status === "idle") c.idle += 1;
    else if (st.usage_status === "active") c.active += 1;
    const h = healthKey(pc, now);
    if (h in c) c[h] += 1;
  }
  return c;
}
