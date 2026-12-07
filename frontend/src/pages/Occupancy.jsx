import PageHeader from "../components/common/PageHeader";
import StatusPill from "../components/common/StatusPill";
import StatusCard from "../components/StatusCard";
import { useLabData } from "../hooks/useLabData";
import { effectiveConnectivity, formatAge, label, summarize } from "../utils/status";

/**
 * Occupancy is inferred from Windows session and power information reported by
 * each PC's agent (phase 4). There are no occupancy sensors.
 */
function Occupancy() {
  const { computers, now } = useLabData();
  const s = summarize(computers, now);

  return (
    <>
      <PageHeader
        title="Occupancy and System Status"
        description="Session, usage, power and connectivity are tracked as separate fields, from each PC's operating system. No occupancy sensors are used."
      />
      <div className="card-grid">
        <StatusCard title="Active" value={s.active} tone="ok" />
        <StatusCard title="Idle" value={s.idle} tone="info" />
        <StatusCard title="Locked" value={s.locked} />
        <StatusCard title="Logged out" value={s.logged_out} />
        <StatusCard title="Sleeping" value={s.sleep} tone="sleep" />
        <StatusCard title="Unreachable" value={s.unreachable} tone="muted" />
      </div>
      <section className="panel table-panel">
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">PC</th>
                <th scope="col">Session</th>
                <th scope="col">Usage</th>
                <th scope="col">Power state</th>
                <th scope="col">Connectivity</th>
                <th scope="col">Last heartbeat</th>
              </tr>
            </thead>
            <tbody>
              {computers.map((pc) => {
                const st = pc.status ?? {};
                const conn = effectiveConnectivity(pc, now);
                return (
                  <tr key={pc.computer_id}>
                    <th scope="row">{pc.computer_id}</th>
                    <td>{conn === "online" ? label(st.session_status) : <span className="muted">Unknown</span>}</td>
                    <td>{conn === "online" && st.usage_status ? <StatusPill value={st.usage_status} /> : <span className="muted">—</span>}</td>
                    <td>{label(st.power_state)}</td>
                    <td><StatusPill value={conn} /></td>
                    <td>{formatAge(st.last_heartbeat, now)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="muted small table-note">
          A PC with no heartbeat for 90 seconds is shown as unreachable. That does not mean it is shut down or has failed.
        </p>
      </section>
    </>
  );
}

export default Occupancy;
