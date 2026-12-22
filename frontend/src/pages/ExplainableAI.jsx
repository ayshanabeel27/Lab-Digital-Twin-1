import { useEffect, useMemo, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import EmptyState from "../components/common/EmptyState";
import StatusPill from "../components/common/StatusPill";
import StatusCard from "../components/StatusCard";
import TimeSeriesChart from "../components/charts/TimeSeriesChart";
import { fetchRiskDrivers, fetchRiskHistory } from "../services/analyticsService";

/*
 * Explainable AI: how the health-risk score is worked out, what drove it
 * across the lab, and how one PC's score changed over time and why. The
 * AI Health Risk page shows the current score per PC; this page explains it.
 */
const RANGES = [
  { key: "24h", label: "24 hours", hours: 24 },
  { key: "7d", label: "7 days", hours: 24 * 7 },
  { key: "30d", label: "30 days", hours: 24 * 30 },
];
const KIND_LABEL = { limit: "Fixed limit", own_history: "Its own history", peers: "Other lab PCs" };
const FEATURE_LABEL = { cpu_temperature: "CPU temperature", cpu_pct: "CPU usage", ram_pct: "RAM usage", disk_pct: "Disk usage", process_count: "Running processes" };
const WARNING_FROM = 25;
const CRITICAL_FROM = 60;

const METHOD = [
  { kind: "limit", title: "Fixed limits", text: "Readings past the limits set in Admin Settings add points: for example +35 for CPU temperature over the warning limit and +60 over the critical limit, +30 or +50 for a nearly full disk, +20 for CPU or RAM over its limit." },
  { kind: "own_history", title: "Its own history", text: "Each PC is compared with its own readings over the last 14 days. A reading far outside what is usual for that PC adds up to +25." },
  { kind: "peers", title: "Other lab PCs", text: "Each PC is compared with the other PCs at the same time. A PC far above the rest adds up to +25, so a PC that is always hot still stands out." },
];

function makeWindow(range) {
  const to = new Date(Math.ceil(Date.now() / 60000) * 60000);
  return { from: new Date(to.getTime() - range.hours * 3600000), to };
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

const driverName = (d) => `${FEATURE_LABEL[d.feature] ?? d.feature} · ${KIND_LABEL[d.kind] ?? d.kind}`;
const dayKey = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
const when = (iso) => new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Level changes, newest first, ignoring the "unknown" gaps when the PC was off. */
function levelChanges(points) {
  const out = [];
  let prev = null;
  for (const p of points) {
    if (p.risk_level === "unknown") continue;
    if (prev && p.risk_level !== prev.risk_level) out.push({ from: prev.risk_level, ...p });
    prev = p;
  }
  return out.reverse();
}

function DriverBars({ drivers }) {
  const max = Math.max(...drivers.map((d) => d.share), 0.01);
  return (
    <div className="bars">
      {drivers.map((d) => (
        <div key={`${d.kind}-${d.feature}`} className="bar-row xai-bar-row" aria-label={`${driverName(d)}: ${Math.round(d.share * 100)}% of all points`}>
          <span className="bar-label">{driverName(d)}</span>
          <span className="bar-track"><span className="bar-fill" style={{ width: `${(100 * d.share) / max}%` }} /></span>
          <span className="bar-value">{Math.round(d.share * 100)}% <span className="muted small">· in {d.count} checks</span></span>
        </div>
      ))}
    </div>
  );
}

function ExplainableAI() {
  const [rangeKey, setRangeKey] = useState("7d");
  const [window_, setWindow] = useState(() => makeWindow(RANGES[1]));
  const [picked, setPicked] = useState(null);
  const range = RANGES.find((r) => r.key === rangeKey);

  const driversRes = useFetch((signal) => fetchRiskDrivers({ ...window_, signal }), [window_.from.getTime()]);
  const d = driversRes.data;
  const byPc = useMemo(() => d?.by_pc ?? [], [d]);
  // Default to the PC with the highest score in the window.
  const worst = useMemo(() => [...byPc].sort((a, b) => (b.max_score ?? -1) - (a.max_score ?? -1))[0]?.computer_id ?? null, [byPc]);
  const selected = picked ?? worst;

  const histRes = useFetch(
    (signal) => (selected ? fetchRiskHistory({ computerId: selected, ...window_, signal }) : Promise.resolve({ points: [] })),
    [selected, window_.from.getTime()]);
  const points = useMemo(() => histRes.data?.points ?? [], [histRes.data]);
  const peak = useMemo(() => points.reduce((m, p) => (p.risk_score != null && (!m || p.risk_score > m.risk_score) ? p : m), null), [points]);
  // The PCs send data only while they are on in Windows, so a week holds a few
  // short sessions. Show one day at a time (the day of the highest score by
  // default) instead of squeezing a few hours into a 7-day axis.
  const days = useMemo(() => [...new Set(points.map((p) => dayKey(p.timestamp)))], [points]);
  const [pickedDay, setPickedDay] = useState(null);
  const day = days.includes(pickedDay) ? pickedDay : (peak ? dayKey(peak.timestamp) : days.at(-1));
  const chart = useMemo(() => points.filter((p) => dayKey(p.timestamp) === day)
    .map((p) => ({ t: new Date(p.timestamp), v: p.risk_score })), [points, day]);
  const span = useMemo(() => {
    if (!chart.length) return window_;
    const pad = 30 * 60000;
    return { from: new Date(chart[0].t.getTime() - pad), to: new Date(chart.at(-1).t.getTime() + pad) };
  }, [chart, window_]);
  const changes = useMemo(() => levelChanges(points).slice(0, 12), [points]);

  const demo = d?.source === "demo";
  const levels = d?.levels ?? {};
  const assessed = d?.assessed ?? 0;
  const raised = (levels.warning ?? 0) + (levels.critical ?? 0);

  return (
    <>
      <PageHeader title="Explainable AI"
        description="How the AI health-risk score is worked out, what drove it across the lab, and why each PC's score went up or down. The AI Health Risk page shows the current score; this page explains it." />
      <div className="toolbar env-toolbar">
        <div className="segmented" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button key={r.key} className={rangeKey === r.key ? "is-on" : ""} aria-pressed={rangeKey === r.key}
              onClick={() => { setRangeKey(r.key); setWindow(makeWindow(r)); }}>{r.label}</button>
          ))}
        </div>
        {demo && <span className="tag tag-demo">Demo data, not real readings</span>}
      </div>

      <section className="panel">
        <div className="panel-head"><h2 className="panel-title">How the score works</h2></div>
        <p className="muted small xai-lead">
          No lab PC has failed yet, so the AI can't learn from past failures. Instead it learns what is normal and adds points
          for each reading that isn't, in three ways. The points add up to a score from 0 to 100:
          healthy below {WARNING_FROM}, warning from {WARNING_FROM}, critical from {CRITICAL_FROM}. Every point on the dashboard comes with the reason behind it.
        </p>
        <div className="xai-method">
          {METHOD.map((m) => (
            <div key={m.kind} className="xai-method-card">
              <span className="tag factor-kind">{m.title}</span>
              <p className="small">{m.text}</p>
            </div>
          ))}
        </div>
      </section>

      {driversRes.error && <EmptyState tone="error" icon="alert" title="Could not load the AI history">{driversRes.error}</EmptyState>}
      {driversRes.loading && <p className="muted">Loading…</p>}
      {d && assessed === 0 && (
        <EmptyState icon="chart" title={`No AI checks in the last ${range.label}`}>
          The AI checks each PC every few minutes while it sends data. The PCs were off or in Ubuntu for this whole range. Try a longer range.
        </EmptyState>
      )}

      {d && assessed > 0 && (
        <>
          <div className="card-grid env-cards">
            <StatusCard title={`AI checks, ${range.label}`} value={String(assessed)} hint={`across ${byPc.filter((p) => p.assessed).length} PCs`} />
            <StatusCard title="Raised to warning or critical" value={String(raised)}
              hint={`${(levels.critical ?? 0)} critical · ${(100 * raised / assessed).toFixed(1)}% of checks`} />
            <StatusCard title="Biggest reason for points" value={d.drivers[0] ? `${Math.round(d.drivers[0].share * 100)}%` : null}
              hint={d.drivers[0] ? driverName(d.drivers[0]) : "No points added"} />
          </div>

          <div className="xai-grid">
            <section className="panel">
              <div className="panel-head">
                <h2 className="panel-title">What drove the scores</h2>
                <span className="muted small">share of all points, {range.label}</span>
              </div>
              {d.drivers.length === 0
                ? <p className="muted small">No reading was unusual enough to add points in this range.</p>
                : <DriverBars drivers={d.drivers} />}
            </section>

            <section className="panel">
              <div className="panel-head">
                <h2 className="panel-title">Per PC</h2>
                <span className="muted small">click a row to see its timeline</span>
              </div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead><tr><th>PC</th><th className="num">Checks</th><th className="num">Average</th><th className="num">Highest</th><th>Worst</th><th>Main reason</th></tr></thead>
                  <tbody>
                    {byPc.map((p) => (
                      <tr key={p.computer_id} className={p.computer_id === selected ? "is-selected" : ""} onClick={() => setPicked(p.computer_id)}
                        tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setPicked(p.computer_id)} aria-selected={p.computer_id === selected}>
                        <th>{p.computer_id}</th>
                        <td className="num">{p.assessed}</td>
                        <td className="num">{p.avg_score ?? "—"}</td>
                        <td className="num">{p.max_score ?? "—"}</td>
                        <td>{p.assessed ? <StatusPill value={p.worst_level} /> : <span className="muted">no data</span>}</td>
                        <td className="xai-wrap">{p.top_driver ? driverName(p.top_driver) : <span className="muted">nothing unusual</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          {selected && (
            <section className="panel">
              <div className="panel-head">
                <h2 className="panel-title">{selected}: risk score over time</h2>
                {peak && <span className="muted small">highest {peak.risk_score} on {when(peak.timestamp)}</span>}
              </div>
              {days.length > 1 && (
                <div className="segmented segmented-sm xai-days" role="group" aria-label="Day">
                  {days.map((k) => <button key={k} className={k === day ? "is-on" : ""} aria-pressed={k === day} onClick={() => setPickedDay(k)}>{k}</button>)}
                </div>
              )}
              {histRes.loading && <p className="muted">Loading…</p>}
              {!histRes.loading && chart.length === 0 && <p className="muted small">No AI checks for {selected} in this range.</p>}
              {chart.length > 0 && (
                <TimeSeriesChart points={chart} from={span.from} to={span.to} unit="" digits={0} gapMs={20 * 60000}
                  reference={{ value: WARNING_FROM, label: "Warning from" }} label={`${selected} risk score on ${day}`} />
              )}
              <h3 className="ai-sub">What changed and why</h3>
              {changes.length === 0 ? (
                <p className="muted small">{chart.length ? `${selected} stayed ${points.find((p) => p.risk_level !== "unknown")?.risk_level ?? "unknown"} the whole time.` : ""}</p>
              ) : (
                <ol className="xai-changes">
                  {changes.map((c) => (
                    <li key={c.timestamp}>
                      <span className="muted small xai-when">{when(c.timestamp)}</span>
                      <span className="xai-change"><StatusPill value={c.from} /> → <StatusPill value={c.risk_level} /> <strong>{c.risk_score}</strong></span>
                      <p className="small">{c.top_factor ? c.top_factor.text : "Back to normal: no reading was unusual any more."}
                        {c.factors?.length > 1 && <span className="muted"> (+{c.factors.length - 1} more reason{c.factors.length > 2 ? "s" : ""})</span>}</p>
                    </li>
                  ))}
                </ol>
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}

export default ExplainableAI;
