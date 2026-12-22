import { Link } from "react-router-dom";
import PageHeader from "../components/common/PageHeader";
import StatusCard from "../components/StatusCard";
import StatusPill from "../components/common/StatusPill";
import EmptyState from "../components/common/EmptyState";
import { useLabData } from "../hooks/useLabData";
import { formatAge, formatValue, healthKey, stateIndicator, summarize } from "../utils/status";

function Overview() {
  const { computers, alerts, environment, energy, now, loading, error } = useLabData();
  const s = summarize(computers, now);
  const openAlerts = alerts.filter((a) => !a.acknowledged);

  if (loading && !computers.length) return <p className="muted">Loading lab status…</p>;

  return (
    <>
      <PageHeader title="Overview" description="Current state of the lab's registered computers, environment and alerts." />

      {error && (
        <EmptyState tone="error" icon="alert" title="Latest refresh failed">
          {error.message} Values below are from the last successful update.
        </EmptyState>
      )}

      <h2 className="group-title">Computers</h2>
      <div className="card-grid">
        <StatusCard title="Registered" value={s.total} hint="PC01–PC11" />
        <StatusCard title="Active" value={s.active} tone="ok" />
        <StatusCard title="Idle" value={s.idle} tone="info" />
        <StatusCard title="Locked" value={s.locked} />
        <StatusCard title="Logged out" value={s.logged_out} />
        <StatusCard title="Sleeping" value={s.sleep} tone="sleep" />
        <StatusCard title="Unreachable" value={s.unreachable} tone="muted" hint="No recent heartbeat" />
        <StatusCard title="Warning" value={s.warning} tone="warn" />
        <StatusCard title="Critical risk" value={s.critical} tone="bad" />
      </div>

      <h2 className="group-title">Environment and energy</h2>
      <div className="card-grid">
        <StatusCard
          title="Ambient temperature"
          value={formatValue(environment?.ambient_temperature, null)}
          unit="°C"
          hint={environment ? `DHT22 · ${formatAge(environment.timestamp, now)}` : "No DHT22 reading yet (phase 5)"}
        />
        <StatusCard
          title="Humidity"
          value={formatValue(environment?.humidity, null)}
          unit="%"
          hint={environment ? `DHT22 · ${formatAge(environment.timestamp, now)}` : "No DHT22 reading yet (phase 5)"}
        />
        <StatusCard
          title="Metered power"
          value={formatValue(energy?.total_active_power, null, 0)}
          unit="W"
          hint={energy?.readings?.length ? `${energy.readings.map((r) => r.computer_id ?? r.meter_id).join(" + ")} · ${formatAge(energy.timestamp, now)}` : "No meter reading yet"}
        />
        <StatusCard title="Open alerts" value={openAlerts.length} tone={openAlerts.length ? "warn" : "ok"} />
      </div>

      <div className="two-col">
        <section className="panel">
          <div className="panel-head">
            <h2 className="panel-title">Computer status</h2>
            <Link to="/computers" className="link">Open monitoring</Link>
          </div>
          <div className="pc-grid">
            {computers.map((pc) => {
              const h = healthKey(pc, now);
              const ind = stateIndicator(pc, now);
              return (
                <Link key={pc.computer_id} to={`/twin?pc=${pc.computer_id}`} className={`pc-tile h-${h}`}>
                  <span className="pc-tile-id">{pc.computer_id}</span>
                  <StatusPill value={h} />
                  <span className="muted small">{ind ? ind.replace("_", " ") : pc.status?.usage_status ?? "—"}</span>
                </Link>
              );
            })}
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2 className="panel-title">Latest alerts</h2>
            <Link to="/alerts" className="link">All alerts</Link>
          </div>
          {openAlerts.length === 0 ? (
            <EmptyState icon="bell" title="No open alerts" />
          ) : (
            <ul className="alert-list">
              {openAlerts.slice(0, 5).map((a) => (
                <li key={a.id} className={`alert-item sev-${a.severity}`}>
                  <div className="alert-top">
                    <strong>{a.computer_id ?? "Lab"}</strong>
                    <StatusPill value={a.severity} />
                    <span className="muted small">{formatAge(a.timestamp, now)}</span>
                  </div>
                  <p>{a.message}</p>
                </li>
              ))}
            </ul>
          )}
          <h3 className="section-title">Latest predictions</h3>
          <p className="muted small">No prediction model has run yet. Risk scores arrive in phase 7.</p>
        </section>
      </div>
    </>
  );
}

export default Overview;
