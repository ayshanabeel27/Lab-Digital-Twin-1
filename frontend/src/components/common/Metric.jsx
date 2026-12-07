import { formatValue } from "../../utils/status";

/** A labelled value with unit; missing values say "Unavailable", never 0. */
function Metric({ label, value, unit, digits = 1, hint }) {
  const text = formatValue(value, unit, digits);
  return (
    <div className="metric">
      <span className="metric-label">{label}</span>
      <span className={`metric-value ${text === null ? "is-missing" : ""}`} title={hint}>
        {text ?? "Unavailable"}
      </span>
    </div>
  );
}

export default Metric;
