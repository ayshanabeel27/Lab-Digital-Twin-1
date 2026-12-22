import { useState } from "react";

/*
 * PC x hour-of-day grid. Each cell is the average minutes per day that PC was
 * on during that hour, on a single-hue light-to-dark scale whose darkest step
 * is the busiest cell in the grid (so a short, sparse range still reads).
 * Hovering a cell shows its exact value; empty cells (never on) stay grey.
 */
const HOURS = Array.from({ length: 24 }, (_, h) => h);

function cellColor(minutes, top) {
  if (!minutes) return "var(--surface-2)";
  const a = 0.15 + 0.85 * Math.min(minutes, top) / top;
  return `rgba(37, 125, 224, ${a.toFixed(2)})`;
}

function UsageHeatmap({ rows, selected, onSelect }) {
  const [hover, setHover] = useState(null);
  const top = Math.max(1, ...rows.flatMap((r) => r.minutes_by_hour));
  return (
    <div className="heatmap" onMouseLeave={() => setHover(null)}>
      <div className="heatmap-grid" role="table" aria-label="Average minutes on per day, by PC and hour of day">
        <div className="heatmap-row heatmap-head" role="row">
          <span className="heatmap-label" />
          {HOURS.map((h) => (
            <span key={h} className="heatmap-hour" role="columnheader">{h % 3 === 0 ? String(h).padStart(2, "0") : ""}</span>
          ))}
        </div>
        {rows.map((r) => (
          <div key={r.computer_id} className={`heatmap-row ${r.computer_id === selected ? "is-selected" : ""}`} role="row">
            <button className="heatmap-label" onClick={() => onSelect?.(r.computer_id)}>{r.computer_id}</button>
            {r.minutes_by_hour.map((m, h) => (
              <span key={h} className="heatmap-cell" role="cell" style={{ background: cellColor(m, top) }}
                onMouseEnter={() => setHover({ pc: r.computer_id, h, m })}
                aria-label={`${r.computer_id} ${h}:00, ${m} minutes`} />
            ))}
          </div>
        ))}
      </div>
      <div className="heatmap-foot">
        <span className="heatmap-legend">
          <span className="muted small">0 min</span>
          <span className="heatmap-ramp" />
          <span className="muted small">{Math.round(top)} min per day</span>
        </span>
        <span className="small heatmap-readout" aria-live="polite">
          {hover ? <><strong>{hover.pc}</strong>, {String(hover.h).padStart(2, "0")}:00–{String(hover.h + 1).padStart(2, "0")}:00: on for {hover.m} min per day on average</> : <span className="muted">Hover a cell for its value</span>}
        </span>
      </div>
    </div>
  );
}

export default UsageHeatmap;
