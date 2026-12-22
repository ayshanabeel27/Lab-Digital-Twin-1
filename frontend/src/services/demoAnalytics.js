/*
 * Demo-mode data for the Telemetry Analytics page. Every response carries
 * source: "demo" so the page labels it. Shapes follow the /api/analytics
 * endpoints. PCs are "on" 09:00-17:00 on weekdays, PC09 runs hot, PC11 is
 * mostly off, so the charts have something realistic to show.
 */
const PCS = Array.from({ length: 11 }, (_, i) => `PC${String(i + 1).padStart(2, "0")}`);
const META = {
  cpu_pct: { unit: "%", warning: 85 },
  ram_pct: { unit: "%", warning: 90 },
  cpu_temperature: { unit: "°C", warning: 80 },
  disk_pct: { unit: "%", warning: 90 },
};

function seeded(n) {
  const x = Math.sin(n * 12.9898) * 43758.5453;
  return x - Math.floor(x);
}

function isOn(pcIndex, t) {
  const d = new Date(t);
  const h = d.getHours() + d.getMinutes() / 60;
  if (d.getDay() === 0 || d.getDay() === 6) return false;
  if (pcIndex === 10) return h >= 10 && h < 12; // PC11 is rarely used
  return h >= 9 + (pcIndex % 3) * 0.5 && h < 16.5 + (pcIndex % 2);
}

function value(metric, i, t) {
  const r = seeded(i * 1000 + Math.floor(t / 60000));
  switch (metric) {
    case "cpu_temperature": return (i === 8 ? 76 : 36 + i * 0.8) + r * 6;
    case "ram_pct": return 38 + i * 2 + r * 10;
    case "disk_pct": return 45 + i * 3;
    default: return (i === 4 ? 22 : 4 + i * 0.6) + r * 14;
  }
}

export function demoTelemetrySeries(metric, from, to, bucketMinutes) {
  const step = bucketMinutes * 60000;
  const series = PCS.map((computer_id, i) => {
    const points = [];
    for (let t = Math.ceil(from / step) * step; t < to; t += step) {
      if (!isOn(i, t)) continue;
      const v = value(metric, i, t);
      points.push({ timestamp: new Date(t).toISOString(), avg: +v.toFixed(1), lo: +(v * 0.85).toFixed(1), hi: +Math.min(100, v * 1.35).toFixed(1) });
    }
    return { computer_id, points };
  }).filter((s) => s.points.length);
  return { ...META[metric], metric, bucket_minutes: bucketMinutes, series, source: "demo" };
}

export function demoUsage(from, to) {
  const days = Math.max((to - from) / 86400000, 1 / 24);
  const computers = PCS.map((computer_id, i) => {
    const byHour = Array(24).fill(0);
    let minutes = 0;
    for (let t = Math.ceil(from / 600000) * 600000; t < to; t += 600000) {
      if (!isOn(i, t)) continue;
      byHour[new Date(t).getHours()] += 10;
      minutes += 10;
    }
    return {
      computer_id,
      hours_on: +(minutes / 60).toFixed(2),
      cpu_pct_avg: +(value("cpu_pct", i, 0) * 0.8).toFixed(1),
      cpu_pct_peak: +Math.min(100, value("cpu_pct", i, 0) * 3).toFixed(1),
      ram_pct_avg: +value("ram_pct", i, 0).toFixed(1),
      cpu_temperature_avg: +value("cpu_temperature", i, 0).toFixed(1),
      cpu_temperature_peak: +(value("cpu_temperature", i, 0) + 12).toFixed(1),
      last_seen: minutes ? new Date(to - 3600000).toISOString() : null,
      minutes_by_hour: byHour.map((m) => +(m / days).toFixed(1)),
    };
  });
  return { days: +days.toFixed(2), timezone: "Asia/Kolkata", computers, source: "demo" };
}

export const REPORT_COLUMNS = [
  ["period_start", "Period start"], ["pcs_used", "PCs used"], ["pc_hours_on", "PC hours on"],
  ["cpu_pct_avg", "Avg CPU %"], ["cpu_temperature_peak", "Peak CPU temp °C"],
  ["room_temp_avg", "Avg room temp °C"], ["room_temp_min", "Min room temp °C"],
  ["room_temp_max", "Max room temp °C"], ["humidity_avg", "Avg humidity %"],
  ["sensor_readings", "Sensor readings"], ["sensor_failed", "Sensor read failures"],
  ["alerts_critical", "Critical alerts"], ["alerts_warning", "Warning alerts"],
  ["alerts_info", "Info alerts"], ["alerts_simulated", "Of which simulated"],
].map(([key, label]) => ({ key, label }));

function localDate(t) {
  const d = new Date(t);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function demoReport(from, to, period = "day") {
  const rows = {};
  for (let t = from; t < to; t += 86400000) {
    const d = new Date(t);
    if (d.getDay() === 0 || d.getDay() === 6) continue; // lab closed at weekends
    const start = new Date(d);
    if (period === "week") start.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    const key = localDate(start);
    const r = rows[key] ?? (rows[key] = { period_start: key, pcs_used: 0, pc_hours_on: 0, cpu_pct_avg: 0, cpu_temperature_peak: 0,
      room_temp_avg: 0, room_temp_min: 99, room_temp_max: 0, humidity_avg: 0, sensor_readings: 0, sensor_failed: 0,
      alerts_critical: 0, alerts_warning: 0, alerts_info: 0, alerts_simulated: 0, _days: 0 });
    const s = seeded(Math.floor(t / 86400000));
    r._days += 1;
    r.pcs_used = Math.max(r.pcs_used, 9 + Math.round(s * 2));
    r.pc_hours_on += +(55 + s * 20).toFixed(1);
    r.cpu_pct_avg += 6 + s * 4;
    r.cpu_temperature_peak = Math.max(r.cpu_temperature_peak, +(84 + s * 8).toFixed(1));
    r.room_temp_avg += 27 + s * 3;
    r.room_temp_min = Math.min(r.room_temp_min, +(24 + s * 2).toFixed(1));
    r.room_temp_max = Math.max(r.room_temp_max, +(30 + s * 4).toFixed(1));
    r.humidity_avg += 52 + s * 8;
    r.sensor_readings += 960;
    r.sensor_failed += Math.round(40 + s * 60);
    r.alerts_critical += s > 0.7 ? 1 : 0;
    r.alerts_warning += Math.round(1 + s * 3);
  }
  const out = Object.values(rows).map(({ _days, ...r }) => ({
    ...r, pc_hours_on: +r.pc_hours_on.toFixed(1), cpu_pct_avg: +(r.cpu_pct_avg / _days).toFixed(1),
    room_temp_avg: +(r.room_temp_avg / _days).toFixed(1), humidity_avg: +(r.humidity_avg / _days).toFixed(1),
  }));
  return { period, timezone: "Asia/Kolkata", columns: REPORT_COLUMNS, rows: out.sort((a, b) => a.period_start.localeCompare(b.period_start)), source: "demo" };
}

export function demoEvents(from, to, computerId) {
  const events = [];
  for (let t = Math.floor(from / 86400000) * 86400000; t < to; t += 86400000) {
    const d = new Date(t);
    if (d.getDay() === 0 || d.getDay() === 6) continue;
    PCS.forEach((pc, i) => {
      if (computerId && pc !== computerId) return;
      const on = t + (3.5 + (i % 3) * 0.5) * 3600000; // 09:00-10:00 local
      const off = t + (11 + (i % 2)) * 3600000;
      [[on, "agent_start"], [on + 60000, "logon"], [on + 7200000, "lock"], [on + 7500000, "unlock"], [off, "logoff"], [off + 30000, "shutdown"]]
        .forEach(([ts, type]) => ts >= from && ts < to && events.push({ computer_id: pc, timestamp: new Date(ts).toISOString(), event_type: type, source: "agent" }));
    });
  }
  return { events: events.sort((a, b) => b.timestamp.localeCompare(a.timestamp)).slice(0, 500), source: "demo" };
}

/*
 * Demo-mode what-if: a crude stand-in for the backend so the page can be
 * tried without the Pi. It only applies the fixed limits, never the learnt
 * patterns, and every result says it is demo data.
 */
export function demoSimulation({ computer_id: id, cpu_pct, ram_pct, disk_pct, room_temp_delta_c = 0, scenario_name }) {
  const i = PCS.indexOf(id);
  const base = { cpu_temperature: i === 8 ? 78 : 38 + i, cpu_pct: 6, ram_pct: 44, disk_pct: 55 + i * 2, process_count: 200 };
  const sim = { ...base };
  if (cpu_pct != null) sim.cpu_pct = cpu_pct;
  if (ram_pct != null) sim.ram_pct = ram_pct;
  if (disk_pct != null) sim.disk_pct = disk_pct;
  sim.cpu_temperature = Math.min(100, base.cpu_temperature + 0.3 * (sim.cpu_pct - base.cpu_pct) + room_temp_delta_c);
  const score = (v) => {
    const f = [];
    if (v.cpu_temperature >= 90) f.push({ feature: "cpu_temperature", kind: "limit", points: 60, text: `CPU temperature ${v.cpu_temperature.toFixed(0)} °C is at or above the critical limit (90 °C).` });
    else if (v.cpu_temperature >= 80) f.push({ feature: "cpu_temperature", kind: "limit", points: 35, text: `CPU temperature ${v.cpu_temperature.toFixed(0)} °C is above the warning limit (80 °C).` });
    if (v.disk_pct >= 97) f.push({ feature: "disk_pct", kind: "limit", points: 50, text: `Disk is ${v.disk_pct.toFixed(0)}% full (critical limit 97%).` });
    else if (v.disk_pct >= 90) f.push({ feature: "disk_pct", kind: "limit", points: 30, text: `Disk is ${v.disk_pct.toFixed(0)}% full (warning limit 90%).` });
    for (const [k, lim, name] of [["cpu_pct", 85, "CPU usage"], ["ram_pct", 90, "RAM usage"]])
      if (v[k] >= lim) f.push({ feature: k, kind: "limit", points: 20, text: `${name} ${v[k].toFixed(0)}% over the last minutes (warning limit ${lim}%).` });
    const s = Math.min(100, f.reduce((a, x) => a + x.points, 0));
    return { risk_score: s, risk_level: s >= 60 ? "critical" : s >= 25 ? "warning" : "healthy", factors: f,
      summary: f[0]?.text ?? "Behaving normally compared with its own history and the other PCs.",
      recommended_action: f.length ? "Demo only: in the real lab this would suggest an action." : null,
      values: Object.fromEntries(Object.entries(v).map(([k, x]) => [k, +x.toFixed(1)])) };
  };
  const warnings = ["Demo mode: only the fixed alert limits are applied. Connect to the Pi for the real simulation."];
  return {
    id: null, simulated: true, source: "demo", scenario_name, created_at: new Date().toISOString(),
    input_parameters: { computer_id: id, cpu_pct, ram_pct, disk_pct, room_temp_delta_c },
    simulation_results: { simulated: true, baseline_time: new Date().toISOString(), baseline: score(base), scenario: score(sim), warnings,
      temperature_model: { source: "assumed", slope_c_per_pct: 0.3, text: "Demo mode: about 3 °C more for every 10 % more CPU is assumed." } },
  };
}
