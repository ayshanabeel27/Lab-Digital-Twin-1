import { useMemo, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import StatusPill from "../components/common/StatusPill";
import ComputerDetails from "../components/ComputerDetails";
import EmptyState from "../components/common/EmptyState";
import Icon from "../components/common/Icon";
import { useLabData } from "../hooks/useLabData";
import { effectiveConnectivity, formatAge, formatValue, healthKey } from "../utils/status";

const HEALTH_FILTERS = ["all", "healthy", "warning", "critical", "unavailable"];

function cell(value, unit, digits = 0) {
  return formatValue(value, unit, digits) ?? <span className="muted">—</span>;
}

function Computers() {
  const { computers, alerts, now } = useLabData();
  const [query, setQuery] = useState("");
  const [health, setHealth] = useState("all");
  const [selected, setSelected] = useState(null);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return computers.filter((pc) => {
      if (health !== "all" && healthKey(pc, now) !== health) return false;
      if (!q) return true;
      return [pc.computer_id, pc.computer_name, pc.room_id].some((v) => v?.toLowerCase().includes(q));
    });
  }, [computers, query, health, now]);

  const selectedPc = computers.find((c) => c.computer_id === selected) ?? null;

  return (
    <>
      <PageHeader title="Computer Monitoring" description="Latest telemetry for every registered computer. Select a row for details." />
      <div className="toolbar">
        <label className="search">
          <Icon name="search" size={16} />
          <span className="sr-only">Search computers</span>
          <input type="search" placeholder="Search PC, name or room" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <div className="segmented" role="group" aria-label="Filter by health">
          {HEALTH_FILTERS.map((h) => (
            <button key={h} className={health === h ? "is-on" : ""} aria-pressed={health === h} onClick={() => setHealth(h)}>
              {h === "all" ? "All" : h[0].toUpperCase() + h.slice(1)}
            </button>
          ))}
        </div>
      </div>

      <div className={`master-detail ${selectedPc ? "has-detail" : ""}`}>
        <section className="panel table-panel">
          {rows.length === 0 ? (
            <EmptyState icon="search" title="No computers match these filters" />
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">PC</th>
                    <th scope="col">Health</th>
                    <th scope="col">Connectivity</th>
                    <th scope="col" className="num">CPU %</th>
                    <th scope="col" className="num">RAM %</th>
                    <th scope="col" className="num">Disk %</th>
                    <th scope="col" className="num">CPU °C</th>
                    <th scope="col">Last heartbeat</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((pc) => {
                    const t = pc.telemetry ?? {};
                    return (
                      <tr
                        key={pc.computer_id}
                        className={selected === pc.computer_id ? "is-selected" : ""}
                        onClick={() => setSelected(pc.computer_id)}
                        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && setSelected(pc.computer_id)}
                        tabIndex={0}
                        aria-selected={selected === pc.computer_id}
                      >
                        <th scope="row">{pc.computer_id}</th>
                        <td><StatusPill value={healthKey(pc, now)} /></td>
                        <td><StatusPill value={effectiveConnectivity(pc, now)} /></td>
                        <td className="num">{cell(t.cpu_pct)}</td>
                        <td className="num">{cell(t.ram_pct)}</td>
                        <td className="num">{cell(t.disk_pct)}</td>
                        <td className="num">{cell(t.cpu_temperature)}</td>
                        <td>{formatAge(pc.status?.last_heartbeat, now)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          <p className="muted small table-note">
            CPU temperature shows "—" when a PC cannot report it. No value is estimated in its place.
          </p>
        </section>

        {selectedPc && (
          <ComputerDetails computer={selectedPc} alerts={alerts} now={now} onClose={() => setSelected(null)} show3dLink />
        )}
      </div>
    </>
  );
}

export default Computers;
