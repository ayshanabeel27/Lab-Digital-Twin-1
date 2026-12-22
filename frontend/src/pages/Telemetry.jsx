import { useEffect, useMemo, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import EmptyState from "../components/common/EmptyState";
import StatusCard from "../components/StatusCard";
import TimeSeriesChart from "../components/charts/TimeSeriesChart";
import CompareBars from "../components/charts/CompareBars";
import UsageHeatmap from "../components/charts/UsageHeatmap";
import { fetchTelemetrySeries, fetchUsage } from "../services/analyticsService";

const RANGES = [
  { key: "24h", label: "24 hours", hours: 24, bucket: 15 },
  { key: "7d", label: "7 days", hours: 24 * 7, bucket: 60 },
  { key: "30d", label: "30 days", hours: 24 * 30, bucket: 240 },
];
const METRICS = [
  { key: "cpu_pct", label: "CPU usage", unit: "%", digits: 1 },
  { key: "ram_pct", label: "RAM usage", unit: "%", digits: 1 },
  { key: "cpu_temperature", label: "CPU temperature", unit: " °C", digits: 1 },
  { key: "disk_pct", label: "Disk used", unit: "%", digits: 0 },
];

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

function makeWindow(range) {
  const to = new Date(Math.ceil(Date.now() / 60000) * 60000);
  return { from: new Date(to.getTime() - range.hours * 3600000), to };
}

function hoursText(h) {
  if (!h) return "0 h";
  return h < 1 ? `${Math.round(h * 60)} min` : `${h.toFixed(1)} h`;
}

function Telemetry() {
  const [rangeKey, setRangeKey] = useState("7d");
  // The time window is fixed when a range is picked, so the charts don't refetch on every render.
  const [window_, setWindow] = useState(() => makeWindow(RANGES[1]));
  const [metricKey, setMetricKey] = useState("cpu_pct");
  const [selected, setSelected] = useState(null);
  const [showTable, setShowTable] = useState(false);
  const range = RANGES.find((r) => r.key === rangeKey);
  const metric = METRICS.find((m) => m.key === metricKey);


  const seriesRes = useFetch(
    (signal) => fetchTelemetrySeries({ metric: metric.key, from: window_.from, to: window_.to, bucketMinutes: range.bucket, signal }),
    [metric.key, window_.from.getTime(), range.bucket],
  );
  const usageRes = useFetch((signal) => fetchUsage({ from: window_.from, to: window_.to, signal }), [window_.from.getTime()]);

  const usage = useMemo(() => usageRes.data?.computers ?? [], [usageRes.data]);
  const series = useMemo(() => seriesRes.data?.series ?? [], [seriesRes.data]);
  const demo = seriesRes.data?.source === "demo" || usageRes.data?.source === "demo";

  // Per-PC average and peak of the chosen metric over the range, from the bucketed series.
  const compare = useMemo(() => {
    const byPc = Object.fromEntries(series.map((s) => [s.computer_id, s.points]));
    const ids = usage.length ? usage.map((u) => u.computer_id) : series.map((s) => s.computer_id);
    return ids
      .map((id) => {
        const pts = byPc[id] ?? [];
        if (!pts.length) return { id, value: null, peak: null };
        const avg = pts.reduce((a, p) => a + p.avg, 0) / pts.length;
        return { id, value: avg, peak: Math.max(...pts.map((p) => p.hi ?? p.avg)) };
      })
      .sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
  }, [series, usage]);

  const focus = selected ?? compare.find((c) => c.value != null)?.id ?? null;
  const focusPoints = useMemo(
    () => (series.find((s) => s.computer_id === focus)?.points ?? []).map((p) => ({ t: new Date(p.timestamp), v: p.avg, lo: p.lo, hi: p.hi })),
    [series, focus],
  );
  const usageRows = [...usage].sort((a, b) => a.computer_id.localeCompare(b.computer_id));
  const totalHours = usage.reduce((a, u) => a + u.hours_on, 0);
  const busiest = [...usage].sort((a, b) => b.hours_on - a.hours_on)[0];
  const hourTotals = Array.from({ length: 24 }, (_, h) => usage.reduce((a, u) => a + (u.minutes_by_hour?.[h] ?? 0), 0));
  const peakHour = hourTotals.some((v) => v > 0) ? hourTotals.indexOf(Math.max(...hourTotals)) : null;
  const error = seriesRes.error || usageRes.error;
  const loading = seriesRes.loading || usageRes.loading;
  const noData = !loading && !error && series.length === 0 && totalHours === 0;

  return (
    <>
      <PageHeader title="Telemetry Analytics"
        description="How the lab PCs were used and how hard they worked, from the 1-minute telemetry the Windows agents send. Time in Ubuntu or switched off is not counted." />
      <div className="toolbar env-toolbar">
        <div className="segmented" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button key={r.key} className={rangeKey === r.key ? "is-on" : ""} aria-pressed={rangeKey === r.key} onClick={() => { setRangeKey(r.key); setWindow(makeWindow(r)); }}>{r.label}</button>
          ))}
        </div>
        {demo && <span className="tag tag-demo">Demo data, not real readings</span>}
        <button className="btn" onClick={() => setShowTable((s) => !s)} aria-pressed={showTable}>{showTable ? "Show charts" : "Show table"}</button>
      </div>

      {error && <EmptyState tone="error" icon="alert" title="Could not load telemetry">{error}</EmptyState>}
      {!error && loading && <p className="muted">Loading…</p>}
      {noData && (
        <EmptyState icon="chart" title={`No telemetry in the last ${range.label}`}>
          The lab PCs were off or in Ubuntu for this whole range. Try a longer range.
        </EmptyState>
      )}

      {!error && !loading && !noData && (
        <>
          <div className="card-grid env-cards">
            <StatusCard title={`PC hours on, ${range.label}`} value={totalHours.toFixed(1)} unit="h"
              hint={`across ${usage.filter((u) => u.hours_on > 0).length} of ${usage.length} PCs`} />
            <StatusCard title="Most used PC" value={busiest?.hours_on ? busiest.computer_id : null}
              hint={busiest?.hours_on ? `${hoursText(busiest.hours_on)} on` : "No usage"} />
            <StatusCard title="Busiest hour" value={peakHour == null ? null : `${String(peakHour).padStart(2, "0")}:00`}
              hint="Most PCs on, lab time" />
          </div>

          {!showTable ? (
            <div className="env-charts">
              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">Compare PCs</h2>
                  <div className="segmented segmented-sm" role="group" aria-label="Measure">
                    {METRICS.map((m) => (
                      <button key={m.key} className={metricKey === m.key ? "is-on" : ""} aria-pressed={metricKey === m.key} onClick={() => setMetricKey(m.key)}>{m.label}</button>
                    ))}
                  </div>
                </div>
                <p className="muted small panel-sub">Average {metric.label} while each PC was on, over the last {range.label}. Click a PC to see it over time.</p>
                <CompareBars rows={compare} unit={metric.unit} digits={metric.digits} max={metric.unit === "%" ? 100 : undefined}
                  limit={seriesRes.data?.warning} selected={focus} onSelect={setSelected} />
              </section>

              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">{focus ?? "—"}: {metric.label} over time</h2>
                  <span className="muted small">{range.bucket >= 60 ? `${range.bucket / 60}-hour` : `${range.bucket}-minute`} averages; band shows lowest to highest</span>
                </div>
                {focusPoints.length ? (
                  <TimeSeriesChart points={focusPoints} from={window_.from} to={window_.to} unit={metric.unit} digits={metric.digits}
                    gapMs={range.bucket * 60000 * 2.5}
                    reference={seriesRes.data?.warning != null ? { value: seriesRes.data.warning, label: "Alert limit" } : null}
                    label={`${focus} ${metric.label} over the last ${range.label}`} />
                ) : (
                  <p className="muted">{focus ? `${focus} sent no ${metric.label.toLowerCase()} data in this range.` : "Pick a PC above."}</p>
                )}
              </section>

              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">When each PC is on</h2>
                  <span className="muted small">Average minutes on per day, by hour of day (lab time)</span>
                </div>
                <UsageHeatmap rows={usageRows} selected={focus} onSelect={setSelected} />
              </section>
            </div>
          ) : (
            <section className="panel table-wrap">
              <table className="data-table">
                <caption className="muted small">Last {range.label}; averages are over the time each PC was on</caption>
                <thead>
                  <tr><th>PC</th><th>Time on</th><th>Avg CPU</th><th>Peak CPU</th><th>Avg RAM</th><th>Avg CPU temp</th><th>Peak CPU temp</th><th>Last seen</th></tr>
                </thead>
                <tbody>
                  {usageRows.map((u) => (
                    <tr key={u.computer_id}>
                      <td><strong>{u.computer_id}</strong></td>
                      <td>{hoursText(u.hours_on)}</td>
                      <td>{u.cpu_pct_avg ?? "—"}{u.cpu_pct_avg != null && "%"}</td>
                      <td>{u.cpu_pct_peak ?? "—"}{u.cpu_pct_peak != null && "%"}</td>
                      <td>{u.ram_pct_avg ?? "—"}{u.ram_pct_avg != null && "%"}</td>
                      <td>{u.cpu_temperature_avg ?? "—"}{u.cpu_temperature_avg != null && " °C"}</td>
                      <td>{u.cpu_temperature_peak ?? "—"}{u.cpu_temperature_peak != null && " °C"}</td>
                      <td className="muted">{u.last_seen ? new Date(u.last_seen).toLocaleString() : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
        </>
      )}
    </>
  );
}

export default Telemetry;
