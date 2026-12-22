import { useEffect, useMemo, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import EmptyState from "../components/common/EmptyState";
import StatusCard from "../components/StatusCard";
import TimeSeriesChart from "../components/charts/TimeSeriesChart";
import { useLabData } from "../hooks/useLabData";
import { fetchEnvironmentHistory } from "../services/labService";
import { formatAge } from "../utils/status";

// Raw 30-second readings for short ranges; server-side averages for long ones.
const RANGES = [
  { key: "6h", label: "6 hours", hours: 6, bucket: null },
  { key: "24h", label: "24 hours", hours: 24, bucket: 5 },
  { key: "7d", label: "7 days", hours: 24 * 7, bucket: 30 },
  { key: "30d", label: "30 days", hours: 24 * 30, bucket: 120 },
];

function stats(points) {
  const vals = points.map((p) => p.v).filter((v) => v !== null && v !== undefined);
  if (!vals.length) return null;
  const lows = points.map((p) => p.lo ?? p.v).filter((v) => v != null);
  const highs = points.map((p) => p.hi ?? p.v).filter((v) => v != null);
  return { min: Math.min(...lows), max: Math.max(...highs), avg: vals.reduce((a, b) => a + b, 0) / vals.length };
}

function Environment() {
  const { environment, now, isDemo } = useLabData();
  const [rangeKey, setRangeKey] = useState("24h");
  const [result, setResult] = useState({ key: null, data: null, window: null, error: null });
  const [showTable, setShowTable] = useState(false);
  const range = RANGES.find((r) => r.key === rangeKey);

  useEffect(() => {
    const controller = new AbortController();
    const to = new Date();
    const from = new Date(to.getTime() - range.hours * 3600000);
    fetchEnvironmentHistory({ from, to, bucketMinutes: range.bucket, signal: controller.signal })
      .then((d) => setResult({ key: range.key, data: d, window: { from, to }, error: null }))
      .catch((err) => err.name !== "AbortError" && setResult({ key: range.key, data: null, window: null, error: err.message }));
    return () => controller.abort();
  }, [range]);

  const loading = result.key !== range.key;
  // While a new range loads, show nothing from the previous range.
  const { data, error, window: window_ } = loading ? { data: null, error: null, window: null } : result;

  const series = useMemo(() => {
    const rows = data?.readings ?? [];
    return {
      temp: rows.map((r) => ({ t: new Date(r.timestamp), v: r.ambient_temperature, lo: r.temperature_min, hi: r.temperature_max })),
      hum: rows.map((r) => ({ t: new Date(r.timestamp), v: r.humidity, lo: r.humidity_min, hi: r.humidity_max })),
    };
  }, [data]);
  const tStats = stats(series.temp);
  const hStats = stats(series.hum);
  // A gap longer than 3 readings (or 3 buckets) breaks the line.
  const gapMs = (range.bucket ? range.bucket * 60 : 30) * 3 * 1000;
  const latest = environment?.reading ?? environment;
  const limit = data?.ambient_temp_warning_c;
  const demo = isDemo || data?.source === "demo";

  return (
    <>
      <PageHeader
        title="Environmental Monitoring"
        description="Lab temperature and humidity from the DHT22 sensor on the Raspberry Pi."
      />
      <div className="toolbar env-toolbar">
        <div className="segmented" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button key={r.key} className={rangeKey === r.key ? "is-on" : ""} aria-pressed={rangeKey === r.key} onClick={() => setRangeKey(r.key)}>
              {r.label}
            </button>
          ))}
        </div>
        {demo && <span className="tag tag-demo">Demo data, not real readings</span>}
        <button className="btn" onClick={() => setShowTable((s) => !s)} aria-pressed={showTable}>
          {showTable ? "Show charts" : "Show table"}
        </button>
      </div>

      <div className="card-grid env-cards">
        <StatusCard title="Temperature now" value={latest?.ambient_temperature?.toFixed?.(1) ?? null} unit="°C"
          hint={latest?.timestamp ? formatAge(latest.timestamp, now) : "No reading yet"}
          tone={limit != null && latest?.ambient_temperature >= limit ? "warn" : "neutral"} />
        <StatusCard title="Humidity now" value={latest?.humidity?.toFixed?.(1) ?? null} unit="%"
          hint={latest?.timestamp ? formatAge(latest.timestamp, now) : "No reading yet"} />
        <StatusCard title={`Temperature, ${range.label}`} value={tStats ? `${tStats.min.toFixed(1)}–${tStats.max.toFixed(1)}` : null} unit="°C"
          hint={tStats ? `Average ${tStats.avg.toFixed(1)} °C` : "No readings in this range"} />
        <StatusCard title={`Humidity, ${range.label}`} value={hStats ? `${hStats.min.toFixed(0)}–${hStats.max.toFixed(0)}` : null} unit="%"
          hint={hStats ? `Average ${hStats.avg.toFixed(1)} %` : "No readings in this range"} />
      </div>

      {error && <EmptyState tone="error" icon="alert" title="Could not load the history">{error}</EmptyState>}
      {!error && loading && !data && <p className="muted">Loading…</p>}
      {!error && data && data.readings.length === 0 && (
        <EmptyState icon="thermo" title="No readings in this time range">
          The Pi may have been switched off. Try a longer range.
        </EmptyState>
      )}

      {!error && data && data.readings.length > 0 && window_ && !showTable && (
        <div className="env-charts">
          <section className="panel">
            <div className="panel-head">
              <h2 className="panel-title">Temperature (°C)</h2>
              <span className="muted small">{range.bucket ? `${range.bucket}-minute averages; shaded band shows min–max` : "Every reading (30 s)"}</span>
            </div>
            <TimeSeriesChart points={series.temp} from={window_.from} to={window_.to} unit="°C" gapMs={gapMs}
              reference={limit != null ? { value: limit, label: "Alert limit" } : null}
              label={`Lab temperature over the last ${range.label}`} />
          </section>
          <section className="panel">
            <div className="panel-head">
              <h2 className="panel-title">Humidity (%)</h2>
              <span className="muted small">Gaps are times with no readings (Pi off)</span>
            </div>
            <TimeSeriesChart points={series.hum} from={window_.from} to={window_.to} unit="%" gapMs={gapMs}
              label={`Lab humidity over the last ${range.label}`} />
          </section>
        </div>
      )}

      {!error && data && data.readings.length > 0 && showTable && (
        <section className="panel table-wrap">
          <table className="data-table">
            <caption className="muted small">
              {data.readings.length} {range.bucket ? `${range.bucket}-minute averages` : "readings"}, newest first
            </caption>
            <thead>
              <tr><th>Time</th><th>Temperature (°C)</th><th>Humidity (%)</th>{range.bucket && <th>Readings</th>}</tr>
            </thead>
            <tbody>
              {[...data.readings].reverse().map((r) => (
                <tr key={r.timestamp}>
                  <td>{new Date(r.timestamp).toLocaleString()}</td>
                  <td>{r.ambient_temperature ?? "—"}{range.bucket && r.temperature_min != null ? ` (${r.temperature_min}–${r.temperature_max})` : ""}</td>
                  <td>{r.humidity ?? "—"}</td>
                  {range.bucket && <td>{r.count ?? "—"}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}

export default Environment;
