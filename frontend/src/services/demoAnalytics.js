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
