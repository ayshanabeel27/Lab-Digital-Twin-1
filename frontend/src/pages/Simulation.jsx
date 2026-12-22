import { useEffect, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import StatusPill from "../components/common/StatusPill";
import { fetchSimulationHistory, fetchSimulationRun, runSimulation } from "../services/analyticsService";
import { IS_DEMO } from "../services/api";

const PCS = Array.from({ length: 11 }, (_, i) => `PC${String(i + 1).padStart(2, "0")}`);
const PRESETS = [
  { key: "full_load", label: "Full CPU load", params: { cpu_pct: 100 }, hint: "Every core busy, e.g. rendering or compiling" },
  { key: "heavy_use", label: "Heavy use", params: { cpu_pct: 85, ram_pct: 92 }, hint: "A heavy lab session" },
  { key: "hot_room", label: "Hot room (+5 °C)", params: { room_temp_delta_c: 5 }, hint: "AC off on a warm afternoon" },
  { key: "disk_full", label: "Disk nearly full", params: { disk_pct: 97 }, hint: "Downloads filling the drive" },
];
const ROWS = [
  ["cpu_temperature", "CPU temperature", " °C"], ["cpu_pct", "CPU usage", "%"], ["ram_pct", "RAM usage", "%"],
  ["disk_pct", "Disk used", "%"], ["process_count", "Processes", ""],
];
const KIND_LABEL = { limit: "Fixed limit", own_history: "Its own history", peers: "Other lab PCs" };
const EMPTY = { cpu_pct: null, ram_pct: null, disk_pct: null, room_temp_delta_c: 0 };

function Slider({ label, unit, value, onChange, min, max, step = 1, offLabel }) {
  const on = value !== null && value !== undefined;
  return (
    <div className="sim-field">
      <label className="sim-label">
        {offLabel ? (
          <input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked ? max : null)} />
        ) : null}
        <span>{label}</span>
        <strong className="sim-val">{on ? `${value > 0 && unit === " °C" ? "+" : ""}${value}${unit}` : offLabel ?? ""}</strong>
      </label>
      <input type="range" min={min} max={max} step={step} value={on ? value : min} disabled={!on}
        onChange={(e) => onChange(Number(e.target.value))} aria-label={label} />
    </div>
  );
}

function Score({ r }) {
  return (
    <div className="sim-score">
      <StatusPill value={r.risk_level} />
      <span className="score-bar"><span className={`score-fill lvl-${r.risk_level}`} style={{ width: `${r.risk_score ?? 0}%` }} /></span>
      <strong>{r.risk_score ?? "—"}</strong><span className="muted small">/ 100</span>
    </div>
  );
}

function Simulation() {
  const [pc, setPc] = useState("PC09");
  const [preset, setPreset] = useState("full_load");
  const [params, setParams] = useState({ ...EMPTY, cpu_pct: 100 });
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState([]);

  const loadHistory = () => fetchSimulationHistory().then((d) => setHistory(d.runs ?? [])).catch(() => {});
  useEffect(() => {
    let live = true;
    fetchSimulationHistory().then((d) => live && setHistory(d.runs ?? [])).catch(() => {});
    return () => { live = false; };
  }, []);

  const set = (k) => (v) => { setPreset("custom"); setParams((p) => ({ ...p, [k]: v })); };
  const pick = (p) => { setPreset(p.key); setParams({ ...EMPTY, ...p.params }); };
  const changed = params.cpu_pct != null || params.ram_pct != null || params.disk_pct != null || params.room_temp_delta_c;

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const body = { computer_id: pc, scenario_name: preset };
      for (const [k, v] of Object.entries(params)) if (v !== null && !(k === "room_temp_delta_c" && v === 0)) body[k] = v;
      setResult(await runSimulation(body));
      loadHistory();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const openRun = async (id) => {
    try {
      const r = await fetchSimulationRun(id);
      setResult(r);
      setPc(r.input_parameters.computer_id);
      setPreset(r.scenario_name);
      setParams({ ...EMPTY, ...Object.fromEntries(Object.entries(r.input_parameters).filter(([k]) => k !== "computer_id")) });
    } catch (err) {
      setError(err.message);
    }
  };

  const res = result?.simulation_results;
  return (
    <>
      <PageHeader title="Simulation and What-if"
        description="Pick a PC and a scenario to see how its CPU temperature and AI risk score would change. Uses the PC's last recorded minutes and its real history; nothing is written to the real data." />
      <div className="sim-layout">
        <section className="panel sim-controls">
          <h2 className="panel-title">Scenario</h2>
          <label className="sim-field sim-pc">PC
            <select value={pc} onChange={(e) => setPc(e.target.value)}>{PCS.map((id) => <option key={id}>{id}</option>)}</select>
          </label>
          <div className="sim-presets" role="group" aria-label="Preset scenarios">
            {PRESETS.map((p) => (
              <button key={p.key} className={`sim-preset ${preset === p.key ? "is-on" : ""}`} onClick={() => pick(p)} aria-pressed={preset === p.key}>
                <strong>{p.label}</strong><span className="muted small">{p.hint}</span>
              </button>
            ))}
          </div>
          <h3 className="ai-sub">Adjust</h3>
          <Slider label="CPU usage" unit="%" value={params.cpu_pct} onChange={set("cpu_pct")} min={0} max={100} offLabel="as recorded" />
          <Slider label="RAM usage" unit="%" value={params.ram_pct} onChange={set("ram_pct")} min={0} max={100} offLabel="as recorded" />
          <Slider label="Disk used" unit="%" value={params.disk_pct} onChange={set("disk_pct")} min={0} max={100} offLabel="as recorded" />
          <Slider label="Room temperature change" unit=" °C" value={params.room_temp_delta_c} onChange={set("room_temp_delta_c")} min={-5} max={10} step={0.5} />
          <div className="sim-actions">
            <button className="btn btn-primary" onClick={run} disabled={busy || !changed}>{busy ? "Simulating…" : "Run simulation"}</button>
            <button className="btn" onClick={() => { setResult(null); setPreset("custom"); setParams(EMPTY); }}>Reset</button>
          </div>
          {error && <p className="note note-error" role="alert">{error}</p>}
          {!IS_DEMO && history.length > 0 && (
            <>
              <h3 className="ai-sub">Earlier runs</h3>
              <ul className="sim-history">
                {history.slice(0, 8).map((h) => (
                  <li key={h.id}><button className="linklike" onClick={() => openRun(h.id)}>
                    {h.computer_id ?? "PC"} · {PRESETS.find((p) => p.key === h.scenario_name)?.label ?? "Custom"}
                  </button> <span className="muted small">{new Date(h.created_at).toLocaleString()}</span></li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section className="panel sim-result" aria-live="polite">
          {!res ? (
            <div className="sim-empty muted">
              <p><strong>Choose a scenario and press “Run simulation”.</strong></p>
              <p className="small">The result compares the PC as it was recorded with the same PC under the scenario, scored by the same AI as the AI Health Risk page.</p>
            </div>
          ) : (
            <>
              <div className="sim-banner">
                <span className="tag tag-demo">Simulated{result.source === "demo" ? " (demo data)" : ""}</span>
                <span className="small muted">{result.input_parameters.computer_id}, based on its readings at {new Date(res.baseline_time).toLocaleString()}</span>
              </div>
              <div className="sim-compare">
                <div><h3 className="ai-sub">As recorded</h3><Score r={res.baseline} /></div>
                <div><h3 className="ai-sub">What-if</h3><Score r={res.scenario} /></div>
              </div>
              <table className="data-table sim-table">
                <thead><tr><th>Reading</th><th className="num">As recorded</th><th className="num">What-if</th><th className="num">Change</th></tr></thead>
                <tbody>
                  {ROWS.map(([k, name, unit]) => {
                    const a = res.baseline.values?.[k];
                    const b = res.scenario.values?.[k];
                    const d = a != null && b != null ? +(b - a).toFixed(1) : null;
                    return (
                      <tr key={k}>
                        <td>{name}{k === "cpu_temperature" && <span className="muted small"> (estimated)</span>}</td>
                        <td className="num">{a == null ? "—" : `${a}${unit}`}</td>
                        <td className="num"><strong>{b == null ? "—" : `${b}${unit}`}</strong></td>
                        <td className={`num ${d > 0 ? "sim-up" : d < 0 ? "sim-down" : "muted"}`}>{d == null ? "—" : d === 0 ? "no change" : `${d > 0 ? "+" : ""}${d}${unit}`}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p className="small sim-model"><strong>How the temperature is estimated:</strong> {res.temperature_model.text}</p>
              {res.warnings.map((w) => <p key={w} className="note note-warn small">{w}</p>)}
              <h3 className="ai-sub">Why the what-if scores {res.scenario.risk_score ?? "—"}</h3>
              {res.scenario.factors.length === 0 ? (
                <p className="muted small">Nothing adds to the score: the readings stay within the limits and in line with its history and the other PCs.</p>
              ) : (
                <ol className="factor-list">
                  {res.scenario.factors.map((f, i) => (
                    <li key={i}><div className="factor-top"><span className="factor-points">+{f.points}</span><span className="tag factor-kind">{KIND_LABEL[f.kind] ?? f.kind}</span></div><p>{f.text}</p></li>
                  ))}
                </ol>
              )}
              {res.scenario.recommended_action && <p className="note note-warn">Recommended: {res.scenario.recommended_action}</p>}
            </>
          )}
        </section>
      </div>
    </>
  );
}

export default Simulation;
