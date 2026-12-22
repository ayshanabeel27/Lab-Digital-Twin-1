import { useEffect, useRef, useState } from "react";

const HEIGHT = 280;
const PAD = { top: 12, right: 16, bottom: 28, left: 46 };
const GAP_MS = 3 * 60 * 1000; // break the line where minutes are missing
const SERIES = [
  { key: "measured_w", label: "Measured (meter)", color: "var(--series-1)" },
  { key: "estimated_w", label: "Estimated (from CPU)", color: "var(--series-2)" },
];

function niceStep(span, count) {
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw);
}

function linePath(points, key, x, y, gapMs) {
  let d = "";
  let last = null;
  for (const p of points) {
    if (p[key] === null) {
      last = null;
      continue;
    }
    d += `${last !== null && p.t - last <= gapMs ? "L" : "M"}${x(p.t).toFixed(1)},${y(p[key]).toFixed(1)}`;
    last = p.t;
  }
  return d;
}

/** Measured and estimated power per minute, on one watt axis starting at 0. */
function PowerChart({ points }) {
  const boxRef = useRef(null);
  const [width, setWidth] = useState(800);
  const [active, setActive] = useState(null);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(280, entry.contentRect.width)));
    observer.observe(boxRef.current);
    return () => observer.disconnect();
  }, []);

  const data = points.map((p) => ({ ...p, t: Date.parse(p.timestamp) }));
  const t0 = data[0].t;
  const t1 = Math.max(data[data.length - 1].t, t0 + 60000);
  const top = Math.max(10, ...data.flatMap((p) => [p.measured_w, p.estimated_w ?? 0]));
  const step = niceStep(top, 4);
  const yMax = Math.ceil(top / step) * step;
  const x = (t) => PAD.left + ((t - t0) / (t1 - t0)) * (width - PAD.left - PAD.right);
  const y = (w) => HEIGHT - PAD.bottom - (Math.max(0, w) / yMax) * (HEIGHT - PAD.top - PAD.bottom);
  const yTicks = Array.from({ length: Math.round(yMax / step) + 1 }, (_, i) => i * step);
  const xTicks = Array.from({ length: width < 520 ? 3 : 5 }, (_, i, a = width < 520 ? 2 : 4) => t0 + ((t1 - t0) * i) / a);
  const multiDay = t1 - t0 > 24 * 3600 * 1000;
  const timeLabel = (t) =>
    new Date(t).toLocaleString([], multiDay ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : { hour: "2-digit", minute: "2-digit" });
  // Long ranges are thinned by the backend, so the normal spacing may exceed 1 minute.
  const spacings = data.slice(1).map((p, i) => p.t - data[i].t).sort((a, b) => a - b);
  const gapMs = Math.max(GAP_MS, 3 * (spacings[Math.floor(spacings.length / 2)] ?? 0));

  const index = active === null ? null : Math.min(active, data.length - 1);
  const point = index === null ? null : data[index];
  const onMove = (e) => {
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
    let best = 0;
    data.forEach((p, i) => {
      if (Math.abs(x(p.t) - px) < Math.abs(x(data[best].t) - px)) best = i;
    });
    setActive(best);
  };
  const onKey = (e) => {
    const delta = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!delta) return;
    e.preventDefault();
    setActive((i) => Math.min(data.length - 1, Math.max(0, (i ?? (delta > 0 ? -1 : data.length)) + delta)));
  };

  return (
    <div className="power-chart" ref={boxRef}>
      <div className="chart-legend">
        {SERIES.map((s) => (
          <span key={s.key} className="legend-item">
            <span className="line-key" style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label="Measured and estimated power in watts over time. Use the left and right arrow keys to read values."
        tabIndex={0}
        onPointerMove={onMove}
        onPointerLeave={() => setActive(null)}
        onKeyDown={onKey}
        onBlur={() => setActive(null)}
      >
        {yTicks.map((w) => (
          <g key={w}>
            <line x1={PAD.left} x2={width - PAD.right} y1={y(w)} y2={y(w)} className="chart-grid" />
            <text x={PAD.left - 8} y={y(w) + 4} textAnchor="end" className="chart-tick">{w}{w === yMax ? " W" : ""}</text>
          </g>
        ))}
        {xTicks.map((t, i) => (
          <text key={t} x={x(t)} y={HEIGHT - 8} className="chart-tick" textAnchor={i === 0 ? "start" : i === xTicks.length - 1 ? "end" : "middle"}>
            {timeLabel(t)}
          </text>
        ))}
        {SERIES.map((s) => (
          <path key={s.key} d={linePath(data, s.key, x, y, gapMs)} fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        ))}
        {point && (
          <>
            <line x1={x(point.t)} x2={x(point.t)} y1={PAD.top} y2={HEIGHT - PAD.bottom} className="chart-cursor" />
            {SERIES.filter((s) => point[s.key] !== null).map((s) => (
              <circle key={s.key} cx={x(point.t)} cy={y(point[s.key])} r="4" fill={s.color} stroke="var(--surface)" strokeWidth="2" />
            ))}
          </>
        )}
      </svg>
      {point && (
        <div
          className="chart-tooltip"
          role="status"
          style={x(point.t) > width / 2 ? { right: width - x(point.t) + 12 } : { left: x(point.t) + 12 }}
        >
          <p className="muted small">{timeLabel(point.t)} · CPU {point.cpu_pct.toFixed(0)}%</p>
          {SERIES.map((s) => (
            <p key={s.key}>
              <span className="line-key" style={{ background: s.color }} /> <strong>{point[s.key]?.toFixed(1) ?? "—"} W</strong>{" "}
              <span className="muted">{s.label}</span>
            </p>
          ))}
          {point.error_pct !== null && <p className="muted small">Error {point.error_pct > 0 ? "+" : ""}{point.error_pct.toFixed(1)}%</p>}
        </div>
      )}
    </div>
  );
}

export default PowerChart;
