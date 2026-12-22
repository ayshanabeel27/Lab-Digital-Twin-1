import { useLayoutEffect, useMemo, useRef, useState } from "react";

/*
 * One-series time chart in plain SVG: a 2px line, an optional min-max band
 * (bucketed data), an optional dashed reference line (e.g. a warning limit),
 * and a crosshair tooltip that snaps to the nearest reading. The line breaks
 * where readings are missing (Pi switched off) instead of drawing across gaps.
 *
 * points: [{ t: Date, v: number|null, lo?: number, hi?: number }] sorted by t
 */
const PAD = { top: 12, right: 16, bottom: 28, left: 44 };

function niceStep(span, target) {
  const raw = span / Math.max(target, 1);
  const pow = 10 ** Math.floor(Math.log10(raw));
  const m = raw / pow;
  return (m >= 5 ? 10 : m >= 2 ? 5 : m >= 1 ? 2 : 1) * pow;
}

function timeTicks(from, to, width) {
  const span = to - from;
  const steps = [15, 30, 60, 120, 180, 360, 720, 1440, 2880, 10080].map((m) => m * 60000);
  const step = steps.find((s) => span / s <= Math.max(2, width / 110)) ?? steps.at(-1);
  const ticks = [];
  const offset = new Date().getTimezoneOffset() * 60000; // align to local midnight/hours
  for (let t = Math.ceil((from - offset) / step) * step + offset; t <= to; t += step) ticks.push(t);
  return { ticks, step };
}

function formatTick(t, step) {
  const d = new Date(t);
  if (step >= 1440 * 60000) return d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
  const time = d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return d.getHours() === 0 && d.getMinutes() === 0 ? d.toLocaleDateString(undefined, { day: "numeric", month: "short" }) : time;
}

function TimeSeriesChart({ points, from, to, unit, digits = 1, gapMs, reference, label, height = 220, color = "var(--series-1)" }) {
  const wrapRef = useRef(null);
  const [width, setWidth] = useState(640);
  const [hover, setHover] = useState(null);

  useLayoutEffect(() => {
    const el = wrapRef.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(280, Math.floor(entry.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const valid = useMemo(() => points.filter((p) => p.v !== null && p.v !== undefined), [points]);
  const innerW = width - PAD.left - PAD.right;
  const innerH = height - PAD.top - PAD.bottom;

  const { y0, y1, yTicks } = useMemo(() => {
    const vals = valid.flatMap((p) => [p.v, p.lo ?? p.v, p.hi ?? p.v]);
    if (reference) vals.push(reference.value);
    let lo = Math.min(...vals);
    let hi = Math.max(...vals);
    if (!Number.isFinite(lo)) [lo, hi] = [0, 1];
    if (hi - lo < 2) [lo, hi] = [lo - 1, hi + 1];
    const step = niceStep(hi - lo, 4);
    const a = Math.floor(lo / step) * step;
    const b = Math.ceil(hi / step) * step;
    const ticks = [];
    for (let v = a; v <= b + step / 2; v += step) ticks.push(Number(v.toFixed(6)));
    return { y0: a, y1: b, yTicks: ticks };
  }, [valid, reference]);

  const x = (t) => PAD.left + ((t - from) / (to - from)) * innerW;
  const y = (v) => PAD.top + (1 - (v - y0) / (y1 - y0)) * innerH;

  // Split into runs at gaps so missing periods stay visibly empty.
  const runs = useMemo(() => {
    const out = [];
    let run = [];
    for (const p of valid) {
      if (run.length && p.t - run[run.length - 1].t > gapMs) {
        out.push(run);
        run = [];
      }
      run.push(p);
    }
    if (run.length) out.push(run);
    return out;
  }, [valid, gapMs]);

  const linePath = (run) => run.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join("");
  const bandPath = (run) => {
    if (!run.every((p) => p.lo != null && p.hi != null)) return null;
    const top = run.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.hi).toFixed(1)}`).join("");
    const bottom = [...run].reverse().map((p) => `L${x(p.t).toFixed(1)},${y(p.lo).toFixed(1)}`).join("");
    return `${top}${bottom}Z`;
  };

  const { ticks: xTicks, step: xStep } = timeTicks(+from, +to, innerW);

  const onMove = (e) => {
    if (!valid.length) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const t = +from + ((e.clientX - rect.left - PAD.left) / innerW) * (to - from);
    let best = valid[0];
    for (const p of valid) if (Math.abs(p.t - t) < Math.abs(best.t - t)) best = p;
    setHover(best);
  };

  const fmt = (v) => `${v.toFixed(digits)} ${unit}`;
  const hx = hover ? x(hover.t) : 0;

  return (
    <div className="ts-chart" ref={wrapRef}>
      <svg width={width} height={height} role="img" aria-label={label} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {yTicks.map((v) => (
          <g key={v}>
            <line className="ts-grid" x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} />
            <text className="ts-axis" x={PAD.left - 6} y={y(v)} dy="0.32em" textAnchor="end">{v}</text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} className="ts-axis" x={x(t)} y={height - 8} textAnchor="middle">{formatTick(t, xStep)}</text>
        ))}
        {reference && reference.value >= y0 && reference.value <= y1 && (
          <g>
            <line className="ts-ref" x1={PAD.left} x2={width - PAD.right} y1={y(reference.value)} y2={y(reference.value)} />
            <text className="ts-ref-label" x={width - PAD.right} y={y(reference.value) - 5 < PAD.top + 8 ? y(reference.value) + 14 : y(reference.value) - 5} textAnchor="end">
              {reference.label} {fmt(reference.value)}
            </text>
          </g>
        )}
        {runs.map((run) => {
          const band = bandPath(run);
          return band && <path key={`b${+run[0].t}`} d={band} fill={color} opacity="0.14" />;
        })}
        {runs.map((run) =>
          run.length === 1 ? (
            <circle key={`p${+run[0].t}`} cx={x(run[0].t)} cy={y(run[0].v)} r="2.5" fill={color} />
          ) : (
            <path key={`l${+run[0].t}`} d={linePath(run)} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
          ),
        )}
        {hover && (
          <g pointerEvents="none">
            <line className="ts-crosshair" x1={hx} x2={hx} y1={PAD.top} y2={PAD.top + innerH} />
            <circle cx={hx} cy={y(hover.v)} r="4.5" fill={color} stroke="var(--surface)" strokeWidth="2" />
          </g>
        )}
      </svg>
      {hover && (
        <div className="ts-tooltip" style={{ left: Math.min(Math.max(hx, 90), width - 90) }}>
          <div className="ts-tooltip-time">{hover.t.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</div>
          <div className="ts-tooltip-row">
            <span className="ts-key" style={{ background: color }} />
            <strong>{fmt(hover.v)}</strong>
            {hover.lo != null && hover.hi != null && <span className="muted"> ({hover.lo.toFixed(digits)}–{hover.hi.toFixed(digits)})</span>}
          </div>
        </div>
      )}
    </div>
  );
}

export default TimeSeriesChart;
