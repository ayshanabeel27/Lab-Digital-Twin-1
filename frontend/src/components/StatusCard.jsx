/** Dashboard KPI card. `tone` adds a coloured accent bar. */
function StatusCard({ title, value, unit, hint, tone = "neutral" }) {
  const missing = value === null || value === undefined;
  return (
    <div className={`status-card tone-${tone}`}>
      <p className="status-card-title">{title}</p>
      <p className={`status-card-value ${missing ? "is-missing" : ""}`}>
        {missing ? "—" : value}
        {!missing && unit && <span className="status-card-unit">{unit}</span>}
      </p>
      {hint && <p className="status-card-hint">{hint}</p>}
    </div>
  );
}

export default StatusCard;
