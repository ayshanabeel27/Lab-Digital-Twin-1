/*
 * DEMONSTRATION DATA — NOT REAL MEASUREMENTS.
 *
 * Used only while VITE_DATA_MODE is "demo" (no backend yet). Every object is
 * tagged source: "demo" and the UI shows a demo banner whenever it is in use.
 * Values were chosen to exercise every UI state (healthy, warning, critical,
 * idle, locked, logged out, sleeping, unreachable); they say nothing about
 * the real lab. No prediction model has produced any of these health levels,
 * so risk_score and model_version are null.
 *
 * Timestamps are generated relative to "now" so the freshness logic can be
 * seen working.
 */
import { PC_MESH_MAP } from "../config/labLayout";

const ago = (seconds, now) => new Date(now - seconds * 1000).toISOString();

// [pc, session, usage, power, heartbeat age s, health, cpu, ram, disk, temp]
const ROWS = [
  ["PC01", "logged_in", "active", "awake", 4, "healthy", 34, 58, 41, null],
  ["PC02", "logged_in", "active", "awake", 6, "warning", 88, 81, 47, null],
  ["PC03", "logged_in", "idle", "awake", 3, "healthy", 3, 37, 52, null],
  ["PC04", "locked", "idle", "awake", 8, "healthy", 2, 41, 39, null],
  ["PC05", "logged_in", "active", "awake", 5, "critical", 97, 94, 96, null],
  ["PC06", "logged_out", null, "awake", 7, "healthy", 1, 22, 44, null],
  ["PC07", null, null, "sleep", 1500, "healthy", null, null, null, null],
  ["PC08", null, null, "unknown", 5400, "unknown", null, null, null, null],
  ["PC09", "logged_in", "active", "awake", 9, "healthy", 21, 49, 35, null],
  ["PC10", null, null, "unknown", null, "unknown", null, null, null, null],
  ["PC11", "logged_in", "idle", "awake", 2, "healthy", 5, 33, 61, null],
];

const meshFor = Object.fromEntries(Object.entries(PC_MESH_MAP).map(([m, pc]) => [pc, m]));

export function demoComputers(now = Date.now()) {
  return ROWS.map(([id, session, usage, power, hbAge, level, cpu, ram, disk, temp]) => {
    const hasTelemetry = cpu !== null;
    return {
      source: "demo",
      computer_id: id,
      room_id: "LAB01",
      computer_name: `Lab PC ${id.slice(2)}`,
      mesh_name: meshFor[id],
      is_enabled: true,
      in_initial_demo: ["PC01", "PC02", "PC03", "PC04", "PC05"].includes(id),
      assigned_meter_id: id === "PC01" ? "METER01" : id === "PC02" ? "METER02" : null,
      status: {
        session_status: session,
        usage_status: usage,
        power_state: power,
        connectivity_status: hbAge !== null && hbAge < 90 ? "online" : "offline",
        last_heartbeat: hbAge === null ? null : ago(hbAge, now),
      },
      health: {
        level,
        risk_score: null,
        model_version: null,
        explanation_summary: "Demo value. No prediction model has run yet.",
        timestamp: hbAge === null ? null : ago(hbAge, now),
      },
      telemetry: hasTelemetry
        ? {
            timestamp: ago(hbAge, now),
            cpu_pct: cpu,
            ram_pct: ram,
            disk_pct: disk,
            cpu_temperature: temp,
            process_count: 120 + Math.round(cpu * 1.5),
            disk_read_rate: +(cpu / 40).toFixed(2),
            disk_write_rate: +(cpu / 60).toFixed(2),
            net_sent_rate: +(cpu / 90).toFixed(2),
            net_recv_rate: +(cpu / 30).toFixed(2),
            data_quality_status: "cpu_temperature unavailable",
          }
        : null,
    };
  });
}

export function demoAlerts(now = Date.now()) {
  return [
    {
      source: "demo",
      id: "demo-1",
      computer_id: "PC05",
      timestamp: ago(240, now),
      alert_type: "sustained_high_cpu",
      severity: "critical",
      message: "CPU above 95% and RAM above 90% for 10 minutes (demo alert).",
      recommended_action: "Check running processes on PC05.",
      acknowledged: false,
    },
    {
      source: "demo",
      id: "demo-2",
      computer_id: "PC02",
      timestamp: ago(600, now),
      alert_type: "high_cpu",
      severity: "warning",
      message: "CPU above 85% for 5 minutes (demo alert).",
      recommended_action: "Monitor; no action needed if workload is expected.",
      acknowledged: false,
    },
    {
      source: "demo",
      id: "demo-3",
      computer_id: "PC08",
      timestamp: ago(5300, now),
      alert_type: "missing_heartbeat",
      severity: "warning",
      message: "No heartbeat for over 90 seconds. PC is unreachable; this does not mean it has failed (demo alert).",
      recommended_action: "Check whether PC08 is powered on and connected to the network.",
      acknowledged: false,
    },
  ];
}

/**
 * Demo-mode DHT22 history, only so the Environment page can be tried without
 * the Pi. It is labelled "Demo data" on the page. The Pi is "off" from 18:00
 * to 09:00, as in the lab, so the charts show gaps the way real data does.
 */
export function demoEnvironmentHistory(fromMs, toMs, bucketMinutes) {
  const stepMs = (bucketMinutes || 0.5) * 60000;
  const readings = [];
  for (let t = Math.ceil(fromMs / stepMs) * stepMs; t < toMs; t += stepMs) {
    const d = new Date(t);
    const hour = d.getHours() + d.getMinutes() / 60;
    if (hour < 9 || hour >= 18) continue;
    const day = Math.floor(t / 86400000);
    const occupancy = Math.sin(((hour - 9) / 9) * Math.PI); // 0 at 9:00 and 18:00, peak midday
    const wobble = Math.sin(t / 900000 + day) * 0.3;
    const temp = 24 + (day % 3) * 0.4 + occupancy * 3.2 + wobble;
    const hum = 58 - occupancy * 9 + Math.cos(t / 1300000) * 1.5;
    const r = (v) => Math.round(v * 10) / 10;
    const row = { timestamp: new Date(t).toISOString(), ambient_temperature: r(temp), humidity: r(hum), source: "demo" };
    if (bucketMinutes) Object.assign(row, { temperature_min: r(temp - 0.4), temperature_max: r(temp + 0.4), humidity_min: r(hum - 1), humidity_max: r(hum + 1) });
    readings.push(row);
  }
  return { readings, bucket_minutes: bucketMinutes || null, ambient_temp_warning_c: 30, source: "demo" };
}

/** Demo-mode health-risk assessments, shaped like the backend's, labelled as demo on the page. */
export function demoPredictions(now = Date.now()) {
  const ts = new Date(now - 120000).toISOString();
  const base = (id, level, score, factors, summary, action) => ({
    computer_id: id, timestamp: ts, model_version: "health-risk-1.0", risk_score: score, risk_level: level,
    prediction_type: "health_risk", prediction_horizon: "current", data_quality: "ok", source: "demo",
    explanation_summary: summary, recommended_action: action,
    explanation: { factors, recent: { cpu_temperature: level === "healthy" ? 38 : 79, cpu_pct: 6, ram_pct: 44, disk_pct: 61, process_count: 205 } },
  });
  const ok = "Behaving normally compared with its own history and the other PCs.";
  return [
    ...["PC01", "PC02", "PC03", "PC04", "PC05", "PC06", "PC07", "PC08", "PC10", "PC11"].map((id) => base(id, "healthy", 0, [], ok, null)),
    base("PC09", "warning", 32.3, [
      { feature: "cpu_temperature", kind: "peers", points: 22.3, text: "CPU temperature 79 °C is far above the other lab PCs (their median is 37 °C)." },
      { feature: "cpu_temperature", kind: "limit", points: 10, text: "CPU temperature 79 °C is within 10 °C of the warning limit (80 °C)." },
    ], "CPU temperature 79 °C is far above the other lab PCs (their median is 37 °C). (+1 more factor)",
    "Check the PC's cooling: clean dust from fans and vents and make sure the airflow is not blocked."),
  ];
}
