import { HEALTH_COLORS, NOT_REGISTERED_COLOR, STATE_COLORS } from "../utils/status";

const HEALTH = [
  ["healthy", "Healthy"],
  ["warning", "Warning / elevated risk"],
  ["critical", "Critical / high risk"],
  ["unavailable", "Unreachable or unknown"],
];
const STATES = [
  ["idle", "Idle"],
  ["locked", "Locked"],
  ["logged_out", "Logged out"],
  ["sleep", "Sleeping"],
];

function TwinLegend() {
  return (
    <div className="legend" aria-label="3D colour legend">
      <div className="legend-group">
        <span className="legend-title">PC colour = health</span>
        {HEALTH.map(([k, text]) => (
          <span key={k} className="legend-item">
            <span className="swatch" style={{ background: HEALTH_COLORS[k] }} />
            {text}
          </span>
        ))}
        <span className="legend-item">
          <span className="swatch swatch-faded" style={{ background: NOT_REGISTERED_COLOR }} />
          Not registered
        </span>
      </div>
      <div className="legend-group">
        <span className="legend-title">Label dot = state</span>
        {STATES.map(([k, text]) => (
          <span key={k} className="legend-item">
            <span className="swatch swatch-round" style={{ background: STATE_COLORS[k] }} />
            {text}
          </span>
        ))}
      </div>
    </div>
  );
}

export default TwinLegend;
