import { useCallback, useState } from "react";
import EmptyState from "../components/common/EmptyState";
import PageHeader from "../components/common/PageHeader";
import PowerChart from "../components/PowerChart";
import StatusCard from "../components/StatusCard";
import { useLabData } from "../hooks/useLabData";
import { usePolling } from "../hooks/usePolling";
import { fetchPowerValidation } from "../services/labService";
import { formatAge, formatValue, isStale } from "../utils/status";
import "./Energy.css";

const PC = "PC01"; // the lab has one meter, on PC01
const RANGES = [["3 hours", 3], ["24 hours", 24], ["7 days", 168]];
const LEVEL_NAMES = { idle: "Idle", normal: "Normal use", medium: "Medium load", high: "High load" };
const QUALITY = {
  no_response: "The meter is not answering. Check its wires to the Pi and that its 230 V side is on.",
  bad_reply: "The meter's replies are corrupted. Check the TX, RX and GND wires.",
  out_of_range: "The meter sent a value outside its range, so that value is left out.",
};
const num = (v, digits = 1) => formatValue(v, null, digits);

function LiveReading({ reading, now }) {
  if (!reading) {
    return (
      <EmptyState icon="bolt" title="No meter reading yet">
        <p>Readings appear here once the PZEM-004T is wired to {PC} and switched on in the Pi collector&apos;s settings.</p>
      </EmptyState>
    );
  }
  const stale = isStale(reading.timestamp, now);
  return (
    <>
      <div className="card-grid">
        <StatusCard title="Power" value={num(reading.active_power)} unit="W" tone={stale ? "muted" : "info"} />
        <StatusCard title="Voltage" value={num(reading.voltage)} unit="V" />
        <StatusCard title="Current" value={num(reading.current, 3)} unit="A" />
        <StatusCard title="Energy counter" value={num(reading.energy_kwh, 3)} unit="kWh" hint="Total since the meter was reset" />
        <StatusCard title="Frequency" value={num(reading.frequency)} unit="Hz" />
        <StatusCard title="Power factor" value={num(reading.power_factor, 2)} />
      </div>
      <p className="muted small energy-source">{reading.meter_id} · {formatAge(reading.timestamp, now)}</p>
      {stale && <p className="note note-warn">This is an old reading. The meter or the Pi collector is not sending now.</p>}
      {QUALITY[reading.data_quality_status] && <p className="note note-warn">{QUALITY[reading.data_quality_status]}</p>}
    </>
  );
}

function Accuracy({ result }) {
  const m = result.metrics;
  const ok = result.status === "ok";
  return (
    <>
      {ok ? (
        <>
          <div className="card-grid">
            <StatusCard title="Accuracy" value={num(m.accuracy_pct)} unit="%" tone="info" hint="100% minus MAPE" />
            <StatusCard title="MAPE" value={num(m.mape_pct)} unit="%" hint="Average error, in percent" />
            <StatusCard title="MAE" value={num(m.mae_w)} unit="W" hint="Average error, in watts" />
            <StatusCard title="RMSE" value={num(m.rmse_w)} unit="W" hint="Counts large errors more" />
            <StatusCard title="Minutes compared" value={m.windows} />
          </div>
          <p className="muted small">
            Estimated power = {num(result.model.idle_w)} W + {num(result.model.w_per_cpu_pct, 2)} W for each 1% of CPU use. Each
            minute is estimated without using its own meter readings, so the accuracy is a fair test.
          </p>
        </>
      ) : (
        <EmptyState title="Not enough data to calculate accuracy yet">
          {result.problems.map((p) => <p key={p}>{p}</p>)}
        </EmptyState>
      )}
      {result.points.length > 1 && <PowerChart points={result.points} />}
      {m.windows > 0 && (
        <div className="table-wrap">
          <table className="data-table is-static">
            <thead>
              <tr>
                <th scope="col">Workload</th>
                <th scope="col">CPU use</th>
                <th scope="col" className="num">Minutes</th>
                <th scope="col" className="num">Measured average</th>
                <th scope="col" className="num">MAE</th>
                <th scope="col" className="num">RMSE</th>
                <th scope="col" className="num">MAPE</th>
              </tr>
            </thead>
            <tbody>
              {result.levels.map((l) => (
                <tr key={l.level}>
                  <th scope="row">{LEVEL_NAMES[l.level] ?? l.level}</th>
                  <td>{l.cpu_from_pct}–{l.cpu_to_pct}%</td>
                  <td className="num">{l.windows}</td>
                  <td className="num">{formatValue(l.measured_avg_w, "W") ?? "—"}</td>
                  <td className="num">{formatValue(l.mae_w, "W") ?? "—"}</td>
                  <td className="num">{formatValue(l.rmse_w, "W") ?? "—"}</td>
                  <td className="num">{formatValue(l.mape_pct, "%") ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function AccuracyPanel({ hours }) {
  const load = useCallback((opts) => fetchPowerValidation(PC, hours, opts), [hours]);
  const { data, error, loading } = usePolling(load, 60000);
  return (
    <>
      {error && <p className="note note-error" role="alert">{error.message}</p>}
      {loading && !data && <p className="muted">Comparing readings…</p>}
      {data && <Accuracy result={data} />}
    </>
  );
}

function Energy() {
  const { energy, now, isDemo } = useLabData();
  const [hours, setHours] = useState(24);
  const reading = energy?.readings?.find((r) => r.computer_id === PC) ?? null;

  return (
    <>
      <PageHeader title="Energy Monitoring" description={`Power measured by the PZEM-004T meter on ${PC}, compared with the power estimated from its CPU use.`} />
      <section className="panel">
        <div className="panel-head"><h2 className="panel-title">{PC} now</h2></div>
        <LiveReading reading={reading} now={now} />
      </section>
      <section className="panel energy-accuracy">
        <div className="panel-head">
          <h2 className="panel-title">
            Estimate accuracy
            {isDemo && <span className="tag tag-demo">Demo</span>}
          </h2>
          <div className="segmented" role="group" aria-label="Time range">
            {RANGES.map(([name, h]) => (
              <button key={h} className={hours === h ? "is-on" : ""} aria-pressed={hours === h} onClick={() => setHours(h)}>{name}</button>
            ))}
          </div>
        </div>
        {isDemo && <p className="note note-warn">These are made-up numbers that show how the page works. They are not {PC}&apos;s real power.</p>}
        <AccuracyPanel key={hours} hours={hours} />
      </section>
    </>
  );
}

export default Energy;
