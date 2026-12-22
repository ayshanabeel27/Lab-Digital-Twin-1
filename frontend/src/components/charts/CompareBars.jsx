import { useState } from "react";

/*
 * Horizontal bars comparing one value across PCs, sorted high to low, with an
 * optional dashed limit line. Bars are neutral; the selected PC is drawn in
 * the series colour. A thin tick shows each PC's peak.
 */
function CompareBars({ rows, unit, max, limit, selected, onSelect, digits = 1 }) {
  const [hover, setHover] = useState(null);
  const scale = Math.max(max ?? 0, limit ?? 0, ...rows.map((r) => r.peak ?? r.value ?? 0), 1);
  const pct = (v) => `${(100 * v) / scale}%`;
  return (
    <div className="bars" onMouseLeave={() => setHover(null)}>
      {rows.map((r) => (
        <button key={r.id} className={`bar-row ${r.id === selected ? "is-selected" : ""}`} onClick={() => onSelect?.(r.id)}
          onMouseEnter={() => setHover(r.id)} aria-pressed={r.id === selected}
          aria-label={`${r.id}: average ${r.value ?? "no data"}${unit}${r.peak != null ? `, peak ${r.peak}${unit}` : ""}`}>
          <span className="bar-label">{r.id}</span>
          <span className="bar-track">
            {r.value != null && <span className="bar-fill" style={{ width: pct(r.value) }} />}
            {r.peak != null && <span className="bar-peak" style={{ left: pct(r.peak) }} />}
            {limit != null && <span className="bar-limit" style={{ left: pct(limit) }} />}
          </span>
          <span className="bar-value">
            {r.value == null ? <span className="muted">no data</span> : `${r.value.toFixed(digits)}${unit}`}
            {hover === r.id && r.peak != null && <span className="muted"> · peak {r.peak.toFixed(digits)}{unit}</span>}
          </span>
        </button>
      ))}
      <div className="bars-key muted small">
        <span><span className="key-bar" /> average</span>
        <span><span className="key-peak" /> highest 1-minute peak</span>
        {limit != null && <span><span className="key-limit" /> alert limit ({limit}{unit})</span>}
      </div>
    </div>
  );
}

export default CompareBars;
