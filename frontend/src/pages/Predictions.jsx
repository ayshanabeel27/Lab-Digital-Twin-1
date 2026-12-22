import { useCallback, useEffect, useMemo, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import StatusPill from "../components/common/StatusPill";
import EmptyState from "../components/common/EmptyState";
import { useLabData } from "../hooks/useLabData";
import { fetchPredictions, runPredictions } from "../services/labService";
import { formatAge } from "../utils/status";

const LEVEL_ORDER = { critical: 0, warning: 1, healthy: 2, unknown: 3 };
const KIND_LABEL = { limit: "Fixed limit", own_history: "Its own history", peers: "Other lab PCs" };
const FEATURE_LABEL = { cpu_temperature: "CPU temperature", cpu_pct: "CPU usage", ram_pct: "RAM usage", disk_pct: "Disk usage", process_count: "Processes" };
const UNITS = { cpu_temperature: " °C", cpu_pct: "%", ram_pct: "%", disk_pct: "%", process_count: "" };

function ScoreBar({ score, level }) {
  const pct = Math.max(0, Math.min(100, score ?? 0));
  return (
    <span className="score-bar" title={`Risk score ${score ?? "—"} of 100`}>
      <span className={`score-fill lvl-${level}`} style={{ width: `${pct}%` }} />
    </span>
  );
}

function Detail({ p, now }) {
  const factors = p.explanation?.factors ?? [];
  const recent = p.explanation?.recent ?? {};
  return (
    <section className="panel ai-detail" aria-live="polite">
      <div className="panel-head">
        <h2 className="panel-title">Why {p.computer_id} is {p.risk_level}</h2>
        <span className="muted small">{formatAge(p.timestamp, now)}</span>
      </div>
      <p className="ai-score-line">
        <StatusPill value={p.risk_level} /> <strong>{p.risk_score ?? "—"}</strong> <span className="muted">/ 100 risk score</span>
      </p>
      {factors.length === 0 ? (
        <p className="muted small">No factor added to the score: its readings are in line with its own history, the other PCs and the limits.</p>
      ) : (
        <ol className="factor-list">
          {factors.map((f, i) => (
            <li key={i}>
              <div className="factor-top">
                <span className="factor-points">+{f.points}</span>
                <span className="tag factor-kind">{KIND_LABEL[f.kind] ?? f.kind}</span>
              </div>
              <p>{f.text}</p>
            </li>
          ))}
        </ol>
      )}
      {p.recommended_action && <p className="note note-warn">Recommended: {p.recommended_action}</p>}
      <h3 className="ai-sub">Readings used (median of the last 10 minutes)</h3>
      <dl className="kv">
        {Object.entries(recent).map(([k, v]) => (
          <div key={k} style={{ display: "contents" }}>
            <dt>{FEATURE_LABEL[k] ?? k}</dt>
            <dd>{v === null || v === undefined ? <span className="muted">not reported</span> : `${v}${UNITS[k] ?? ""}`}</dd>
          </div>
        ))}
      </dl>
      <p className="muted small">Model {p.model_version} · data quality: {p.data_quality}</p>
    </section>
  );
}

function Predictions() {
  const { now, isDemo } = useLabData();
  const [state, setState] = useState({ loaded: false, data: [], error: null, demo: false });
  const [selected, setSelected] = useState(null);
  const [running, setRunning] = useState(false);

  const load = useCallback((signal) => {
    return fetchPredictions({ signal })
      .then((d) => setState({ loaded: true, data: d.predictions ?? [], error: null, demo: d.source === "demo" }))
      .catch((err) => err.name !== "AbortError" && setState((s) => ({ ...s, loaded: true, error: err.message })));
  }, []);

  useEffect(() => {
    const c = new AbortController();
    load(c.signal);
    const id = setInterval(() => load(), 60000);
    return () => {
      c.abort();
      clearInterval(id);
    };
  }, [load]);

  const rows = useMemo(
    () => [...state.data].sort((a, b) => LEVEL_ORDER[a.risk_level] - LEVEL_ORDER[b.risk_level] || (b.risk_score ?? 0) - (a.risk_score ?? 0)),
    [state.data],
  );
  const counts = rows.reduce((acc, p) => ({ ...acc, [p.risk_level]: (acc[p.risk_level] ?? 0) + 1 }), {});
  const current = rows.find((p) => p.computer_id === selected) ?? null;

  const runNow = async () => {
    setRunning(true);
    try {
      await runPredictions();
      await load();
    } catch (err) {
      setState((s) => ({ ...s, error: err.message }));
    } finally {
      setRunning(false);
    }
  };

  return (
    <>
      <PageHeader
        title="AI Health Risk"
        description="Each PC's recent behaviour compared with its own history, the other lab PCs and the alert limits. Every point of the score is explained."
        actions={
          <button className="btn" onClick={runNow} disabled={isDemo || running} title={isDemo ? "Needs the backend" : "Assess all PCs now"}>
            {running ? "Assessing…" : "Assess now"}
          </button>
        }
      />
      <div className="toolbar ai-toolbar">
        {["critical", "warning", "healthy"].map((l) => (
          <span key={l} className="ai-count">
            <StatusPill value={l} /> <strong>{counts[l] ?? 0}</strong>
          </span>
        ))}
        {state.demo && <span className="tag tag-demo">Demo data, not real assessments</span>}
        <span className="muted small ai-note">Not a failure probability: the lab has no recorded failures to learn from yet.</span>
      </div>
      {state.error && <p className="note note-error" role="alert">{state.error}</p>}
      {state.loaded && rows.length === 0 && !state.error && (
        <EmptyState icon="spark" title="No assessments yet">
          The backend assesses every PC that sent data in the last 10 minutes, every 5 minutes. Switch on the lab PCs and the Pi, or press “Assess now”.
        </EmptyState>
      )}
      {rows.length > 0 && (
        <div className={`master-detail ${current ? "has-detail" : ""}`}>
          <section className="panel table-panel">
            <div className="table-wrap">
              <table className="data-table ai-table">
                <thead>
                  <tr><th>PC</th><th>Level</th><th>Risk score</th><th>Main reason</th><th>Assessed</th></tr>
                </thead>
                <tbody>
                  {rows.map((p) => (
                    <tr key={p.computer_id} className={p.computer_id === selected ? "is-selected" : ""}
                      onClick={() => setSelected(p.computer_id === selected ? null : p.computer_id)}
                      tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setSelected(p.computer_id)} aria-selected={p.computer_id === selected}>
                      <td><strong>{p.computer_id}</strong></td>
                      <td><StatusPill value={p.risk_level} /></td>
                      <td className="ai-score-cell"><ScoreBar score={p.risk_score} level={p.risk_level} /> <span>{p.risk_score ?? "—"}</span></td>
                      <td className="ai-reason">{p.explanation_summary}</td>
                      <td className="muted">{formatAge(p.timestamp, now)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="table-note muted small">Click a PC to see why it got its score.</p>
          </section>
          {current && <Detail p={current} now={now} />}
        </div>
      )}
    </>
  );
}

export default Predictions;
