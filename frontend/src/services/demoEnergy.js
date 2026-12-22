/*
 * DEMONSTRATION DATA — NOT REAL MEASUREMENTS.
 *
 * An invented 80-minute workload test (idle, normal, medium, high) in the same
 * shape as GET /analytics/telemetry-validation, so the Energy page can be seen
 * without the meter. The numbers say nothing about PC01's real power use.
 */
const IDLE_W = 42;
const W_PER_PCT = 0.85;
const PHASES = [["idle", 0, 10, 4], ["normal", 10, 40, 24], ["medium", 40, 70, 55], ["high", 70, 100, 90]];

function metrics(points) {
  const n = points.length;
  const err = points.map((p) => p.estimated_w - p.measured_w);
  const mean = (values) => values.reduce((a, b) => a + b, 0) / n;
  const mape = mean(points.map((p) => Math.abs(p.error_pct)));
  return {
    windows: n,
    mae_w: mean(err.map(Math.abs)),
    rmse_w: Math.sqrt(mean(err.map((e) => e * e))),
    bias_w: mean(err),
    mape_pct: mape,
    accuracy_pct: 100 - mape,
  };
}

export function demoPowerValidation(computerId, hours, now = Date.now()) {
  const start = Math.floor(now / 60000) * 60000 - 85 * 60000;
  const points = Array.from({ length: 80 }, (_, i) => {
    const cpu = PHASES[Math.floor(i / 20)][3] + 4 * Math.sin(i * 1.3);
    const measured = IDLE_W + W_PER_PCT * cpu + 3 * Math.sin(i * 2.1) + 2 * Math.cos(i * 0.7);
    const estimated = IDLE_W + W_PER_PCT * cpu;
    return {
      timestamp: new Date(start + i * 60000).toISOString(),
      measured_w: measured,
      estimated_w: estimated,
      error_pct: ((estimated - measured) / measured) * 100,
      cpu_pct: cpu,
    };
  });
  return {
    source: "demo",
    computer_id: computerId,
    from: new Date(now - hours * 3600 * 1000).toISOString(),
    to: new Date(now).toISOString(),
    status: "ok",
    problems: [],
    model: { idle_w: IDLE_W, w_per_cpu_pct: W_PER_PCT },
    metrics: metrics(points),
    levels: PHASES.map(([level, from, to], k) => {
      const group = points.slice(k * 20, k * 20 + 20);
      return {
        level,
        cpu_from_pct: from,
        cpu_to_pct: to,
        measured_avg_w: group.reduce((a, p) => a + p.measured_w, 0) / group.length,
        ...metrics(group),
      };
    }),
    points,
  };
}
