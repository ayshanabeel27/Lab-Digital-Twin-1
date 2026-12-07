import { Link } from "react-router-dom";
import StatusPill from "./common/StatusPill";
import Metric from "./common/Metric";
import EmptyState from "./common/EmptyState";
import {
  effectiveConnectivity,
  formatAge,
  formatTime,
  healthKey,
  isStale,
  label,
  stateIndicator,
} from "../utils/status";

/** Details for one computer: status dimensions, health, latest telemetry, alerts. */
function ComputerDetails({ computer, alerts = [], now, onClose, show3dLink = false }) {
  if (!computer) {
    return (
      <section className="panel details-panel">
        <h2 className="panel-title">Computer details</h2>
        <EmptyState icon="monitor" title="No computer selected">
          Select a computer in the 3D lab or the table to see its status, health and telemetry.
        </EmptyState>
      </section>
    );
  }

  const conn = effectiveConnectivity(computer, now);
  const health = healthKey(computer, now);
  const indicator = stateIndicator(computer, now);
  const st = computer.status ?? {};
  const t = computer.telemetry;
  const telemetryStale = t && isStale(t.timestamp, now);
  const pcAlerts = alerts.filter((a) => a.computer_id === computer.computer_id && !a.acknowledged);

  return (
    <section className="panel details-panel" aria-labelledby="details-title">
      <div className="details-head">
        <div>
          <h2 id="details-title" className="details-id">{computer.computer_id}</h2>
          <p className="muted">
            {computer.computer_name} · Room {computer.room_id}
            {computer.source === "demo" && <span className="tag tag-demo">Demo</span>}
          </p>
        </div>
        <div className="details-actions">
          {show3dLink && (
            <Link className="btn btn-ghost" to={`/twin?pc=${computer.computer_id}`}>View in 3D</Link>
          )}
          {onClose && (
            <button className="btn btn-ghost" onClick={onClose} aria-label="Close details">Close</button>
          )}
        </div>
      </div>

      <div className="details-pills">
        <StatusPill value={health} text={`Health: ${label(health)}`} />
        <StatusPill value={conn} />
        {indicator && <StatusPill value={indicator} />}
      </div>

      <h3 className="section-title">Status</h3>
      <dl className="kv">
        <dt>Session</dt><dd>{label(st.session_status)}</dd>
        <dt>Usage</dt><dd>{label(st.usage_status)}</dd>
        <dt>Power state</dt><dd>{label(st.power_state)}</dd>
        <dt>Connectivity</dt><dd>{label(conn)}</dd>
        <dt>Last heartbeat</dt>
        <dd title={formatTime(st.last_heartbeat)}>{formatAge(st.last_heartbeat, now)}</dd>
      </dl>
      {conn === "unreachable" && (
        <p className="note note-warn">
          No recent heartbeat. The PC may be switched off, asleep without reporting, or off the
          network. This is not a confirmed hardware failure.
        </p>
      )}

      <h3 className="section-title">Health and prediction</h3>
      <dl className="kv">
        <dt>Risk level</dt><dd>{label(computer.health?.level)}</dd>
        <dt>Risk score</dt><dd>{computer.health?.risk_score ?? "No prediction yet"}</dd>
        <dt>Model version</dt><dd>{computer.health?.model_version ?? "—"}</dd>
      </dl>
      {computer.health?.explanation_summary && (
        <p className="muted small">{computer.health.explanation_summary}</p>
      )}

      <h3 className="section-title">
        Latest telemetry
        {t && <span className="muted small"> · {formatAge(t.timestamp, now)}</span>}
      </h3>
      {!t ? (
        <EmptyState icon="monitor" title="No telemetry received">
          The monitoring agent has not reported from this computer.
        </EmptyState>
      ) : (
        <>
          {telemetryStale && (
            <p className="note note-warn">These readings are out of date ({formatTime(t.timestamp)}).</p>
          )}
          <div className={`metric-grid ${telemetryStale ? "is-stale" : ""}`}>
            <Metric label="CPU usage" value={t.cpu_pct} unit="%" />
            <Metric label="RAM usage" value={t.ram_pct} unit="%" />
            <Metric label="Disk usage" value={t.disk_pct} unit="%" />
            <Metric label="CPU temperature" value={t.cpu_temperature} unit="°C" hint="Hardware-dependent; shown as unavailable when the PC cannot report it" />
            <Metric label="Fan speed" value={t.fan_rpm} unit="RPM" digits={0} />
            <Metric label="Processes" value={t.process_count} digits={0} />
            <Metric label="Disk read" value={t.disk_read_rate} unit="MB/s" digits={2} />
            <Metric label="Disk write" value={t.disk_write_rate} unit="MB/s" digits={2} />
            <Metric label="Network out" value={t.net_sent_rate} unit="MB/s" digits={2} />
            <Metric label="Network in" value={t.net_recv_rate} unit="MB/s" digits={2} />
          </div>
        </>
      )}

      <h3 className="section-title">Energy</h3>
      <p className="muted small">
        {computer.assigned_meter_id
          ? `Metered by ${computer.assigned_meter_id}. Meter readings arrive in phase 5.`
          : "No energy meter assigned. Power is not measured for this PC."}
      </p>

      <h3 className="section-title">Open alerts</h3>
      {pcAlerts.length === 0 ? (
        <p className="muted small">No open alerts.</p>
      ) : (
        <ul className="alert-list compact">
          {pcAlerts.map((a) => (
            <li key={a.id} className={`alert-item sev-${a.severity}`}>
              <StatusPill value={a.severity} />
              <span>{a.message}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default ComputerDetails;
