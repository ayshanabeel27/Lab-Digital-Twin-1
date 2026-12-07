import { HEALTH_COLORS, STATE_COLORS, label } from "../../utils/status";

const TONES = {
  ...HEALTH_COLORS,
  ...STATE_COLORS,
  online: HEALTH_COLORS.healthy,
  unreachable: HEALTH_COLORS.unavailable,
  unknown: HEALTH_COLORS.unavailable,
  active: HEALTH_COLORS.healthy,
};

/** Coloured dot + text. Text is always present so colour is never the only cue. */
function StatusPill({ value, text, tone }) {
  const color = TONES[tone ?? value] ?? "#8c96a3";
  return (
    <span className="pill" style={{ "--pill": color }}>
      <span className="pill-dot" aria-hidden="true" />
      {text ?? label(value)}
    </span>
  );
}

export default StatusPill;
