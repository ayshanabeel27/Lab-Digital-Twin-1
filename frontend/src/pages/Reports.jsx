import { useEffect, useMemo, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import EmptyState from "../components/common/EmptyState";
import StatusPill from "../components/common/StatusPill";
import StatusCard from "../components/StatusCard";
import { fetchAlertHistory, fetchEvents, fetchReport } from "../services/analyticsService";

const RANGES = [
  { key: "7d", label: "7 days", days: 7 },
  { key: "31d", label: "31 days", days: 31 },
];
const EVENT_LABEL = {
  logon: "Logged on", logoff: "Logged off", lock: "Locked", unlock: "Unlocked", sleep: "Went to sleep",
  wake: "Woke up", shutdown: "Shut down", agent_start: "Agent started (PC on)", agent_stop: "Agent stopped",
  heartbeat_timeout: "Stopped responding",
};
const NUMERIC_COLS = new Set(["pcs_used", "pc_hours_on", "cpu_pct_avg", "cpu_temperature_peak", "room_temp_avg", "room_temp_min",
  "room_temp_max", "humidity_avg", "sensor_readings", "sensor_failed", "alerts_critical", "alerts_warning", "alerts_info", "alerts_simulated"]);

function makeWindow(days) {
  const to = new Date(Math.ceil(Date.now() / 60000) * 60000);
  return { from: new Date(to.getTime() - days * 86400000), to };
}

function useFetch(fn, deps) {
  const [state, setState] = useState({ key: null, data: null, error: null });
  const key = JSON.stringify(deps);
  useEffect(() => {
    const controller = new AbortController();
    fn(controller.signal)
      .then((data) => setState({ key, data, error: null }))
      .catch((err) => err.name !== "AbortError" && setState({ key, data: null, error: err.message }));
    return () => controller.abort();
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return state.key === key ? state : { key, data: null, error: null, loading: true };
}

function periodLabel(iso, period) {
  const d = new Date(`${iso}T00:00:00`);
  const day = d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
  return period === "week" ? `Week of ${d.toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : day;
}

function downloadCsv(report, range) {
  const cell = (v) => (v === null || v === undefined ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
  const lines = [report.columns.map((c) => cell(c.label)).join(",")];
  for (const r of report.rows) lines.push(report.columns.map((c) => cell(r[c.key])).join(","));
  if (report.source === "demo") lines.push("", "DEMO DATA - not real lab readings");
  // The BOM makes Excel read the °C signs correctly.
  const blob = new Blob(["\ufeff" + lines.join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `lab-report-${report.period}-${range.from.toISOString().slice(0, 10)}-to-${range.to.toISOString().slice(0, 10)}${report.source === "demo" ? "-DEMO" : ""}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function Reports() {
  const [rangeKey, setRangeKey] = useState("7d");
  const [window_, setWindow] = useState(() => makeWindow(7));
  const [period, setPeriod] = useState("day");
  const [tab, setTab] = useState("summary");
  const [pc, setPc] = useState("");

  const report = useFetch((signal) => fetchReport({ ...window_, period, signal }), [window_.from.getTime(), period]);
  const alerts = useFetch((signal) => fetchAlertHistory({ ...window_, signal }), [window_.from.getTime()]);
  const events = useFetch((signal) => fetchEvents({ ...window_, computerId: pc || undefined, signal }), [window_.from.getTime(), pc]);

  const rows = useMemo(() => report.data?.rows ?? [], [report.data]);
  const columns = report.data?.columns ?? [];
  const demo = [report, alerts, events].some((r) => r.data?.source === "demo");
  const totals = useMemo(() => {
    const sum = (k) => rows.reduce((a, r) => a + (r[k] ?? 0), 0);
    const vals = (k) => rows.map((r) => r[k]).filter((v) => v != null);
    const readings = sum("sensor_readings");
    return {
      hours: sum("pc_hours_on"), crit: sum("alerts_critical"), warn: sum("alerts_warning"), sim: sum("alerts_simulated"),
      tmin: vals("room_temp_min").length ? Math.min(...vals("room_temp_min")) : null,
      tmax: vals("room_temp_max").length ? Math.max(...vals("room_temp_max")) : null,
      failPct: readings ? (100 * sum("sensor_failed")) / readings : null,
    };
  }, [rows]);
  const alertList = alerts.data?.alerts ?? [];
  const eventList = events.data?.events ?? [];

  return (
    <>
      <PageHeader title="Reports and History"
        description="A day-by-day or week-by-week summary of the lab, plus the alert and PC event history. Download it as CSV for your report or Excel." />
      <div className="toolbar env-toolbar">
        <div className="segmented" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button key={r.key} className={rangeKey === r.key ? "is-on" : ""} aria-pressed={rangeKey === r.key}
              onClick={() => { setRangeKey(r.key); setWindow(makeWindow(r.days)); }}>{r.label}</button>
          ))}
        </div>
        <div className="segmented" role="group" aria-label="Group by">
          {[["day", "Daily"], ["week", "Weekly"]].map(([k, l]) => (
            <button key={k} className={period === k ? "is-on" : ""} aria-pressed={period === k} onClick={() => setPeriod(k)}>{l}</button>
          ))}
        </div>
        {demo && <span className="tag tag-demo">Demo data, not real readings</span>}
        <button className="btn btn-primary" disabled={!rows.length} onClick={() => downloadCsv(report.data, window_)}>Download CSV</button>
      </div>

      {report.error && <EmptyState tone="error" icon="alert" title="Could not load the report">{report.error}</EmptyState>}
      {report.loading && <p className="muted">Loading…</p>}

      {report.data && (
        <>
          <div className="card-grid env-cards">
            <StatusCard title={`PC hours on, ${RANGES.find((r) => r.key === rangeKey).label}`} value={totals.hours.toFixed(1)} unit="h"
              hint="Windows time only" />
            <StatusCard title="Alerts" value={String(totals.crit + totals.warn)}
              hint={`${totals.crit} critical, ${totals.warn} warning${totals.sim ? `; ${totals.sim} simulated` : ""}`}
              tone={totals.crit ? "warn" : "neutral"} />
            <StatusCard title="Room temperature range" value={totals.tmin == null ? null : `${totals.tmin.toFixed(1)}–${totals.tmax.toFixed(1)}`} unit="°C"
              hint="Lowest and highest DHT22 reading" />
            <StatusCard title="Sensor read failures" value={totals.failPct == null ? null : totals.failPct.toFixed(0)} unit="%"
              hint="Of all DHT22 readings" tone={totals.failPct > 10 ? "warn" : "neutral"} />
          </div>

          <div className="tabs" role="tablist">
            {[["summary", "Summary"], ["alerts", `Alerts (${alertList.length})`], ["events", "PC events"]].map(([k, l]) => (
              <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "is-on" : ""} onClick={() => setTab(k)}>{l}</button>
            ))}
          </div>

          {tab === "summary" && (rows.length === 0 ? (
            <EmptyState icon="doc" title="No data in this range">The Pi and the lab PCs were off for the whole range.</EmptyState>
          ) : (
            <section className="panel table-panel">
              <div className="table-wrap">
                <table className="data-table report-table">
                  <thead><tr>{columns.map((c) => <th key={c.key} className={NUMERIC_COLS.has(c.key) ? "num" : ""}>{c.key === "period_start" ? (period === "week" ? "Week" : "Day") : c.label}</th>)}</tr></thead>
                  <tbody>
                    {[...rows].reverse().map((r) => (
                      <tr key={r.period_start}>
                        {columns.map((c) => (
                          <td key={c.key} className={NUMERIC_COLS.has(c.key) ? "num" : ""}>
                            {c.key === "period_start" ? <strong>{periodLabel(r.period_start, period)}</strong> : (r[c.key] ?? <span className="muted">—</span>)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="table-note muted small">Days are in lab time ({report.data.timezone}). “—” means no data that day (e.g. the Pi was off or no PC had a temperature sensor).</p>
            </section>
          ))}

          {tab === "alerts" && (alertList.length === 0 ? (
            <EmptyState icon="bell" title="No alerts in this range" />
          ) : (
            <section className="panel table-panel">
              <div className="table-wrap">
                <table className="data-table">
                  <thead><tr><th>Time</th><th>PC</th><th>Severity</th><th>Alert</th><th>Status</th></tr></thead>
                  <tbody>
                    {alertList.map((a) => (
                      <tr key={a.id}>
                        <td className="nowrap">{new Date(a.timestamp).toLocaleString()}</td>
                        <td>{a.computer_id ?? "Room"}</td>
                        <td><StatusPill value={a.severity === "info" ? "healthy" : a.severity} text={a.severity} /></td>
                        <td>{a.message}{a.details?.simulated && <span className="tag tag-demo tag-inline">Simulated</span>}</td>
                        <td className="muted">{a.resolved_at ? "Resolved" : a.acknowledged ? "Acknowledged" : "Open"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ))}

          {tab === "events" && (
            <section className="panel table-panel">
              <div className="panel-head events-head">
                <label className="small">PC{" "}
                  <select value={pc} onChange={(e) => setPc(e.target.value)}>
                    <option value="">All PCs</option>
                    {Array.from({ length: 11 }, (_, i) => `PC${String(i + 1).padStart(2, "0")}`).map((id) => <option key={id}>{id}</option>)}
                  </select>
                </label>
                <span className="muted small">{events.loading ? "Loading…" : `${eventList.length} events${eventList.length >= 500 ? " (newest 500)" : ""}`}</span>
              </div>
              {events.error && <p className="note note-error">{events.error}</p>}
              {!events.loading && eventList.length === 0 && <p className="muted table-note">No events in this range.</p>}
              {eventList.length > 0 && (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead><tr><th>Time</th><th>PC</th><th>Event</th><th>Recorded by</th></tr></thead>
                    <tbody>
                      {eventList.map((e, i) => (
                        <tr key={`${e.computer_id}${e.timestamp}${i}`}>
                          <td className="nowrap">{new Date(e.timestamp).toLocaleString()}</td>
                          <td>{e.computer_id}</td>
                          <td>{EVENT_LABEL[e.event_type] ?? e.event_type}</td>
                          <td className="muted">{e.source === "watchdog" ? "Pi (no heartbeat)" : "PC agent"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}

export default Reports;
