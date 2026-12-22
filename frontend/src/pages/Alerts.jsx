import { useState } from "react";
import PageHeader from "../components/common/PageHeader";
import StatusPill from "../components/common/StatusPill";
import EmptyState from "../components/common/EmptyState";
import EmailAlertSettings from "../components/EmailAlertSettings";
import { useLabData } from "../hooks/useLabData";
import { formatAge, formatTime } from "../utils/status";
import { acknowledgeAlert } from "../services/labService";

const FILTERS = ["all", "critical", "warning"];

function Alerts() {
  const { alerts, now, isDemo, refresh } = useLabData();
  const [severity, setSeverity] = useState("all");
  const [ackError, setAckError] = useState(null);

  const acknowledge = async (id) => {
    setAckError(null);
    try {
      await acknowledgeAlert(id);
      refresh();
    } catch (err) {
      setAckError(err.message);
    }
  };
  const rows = alerts.filter((a) => severity === "all" || a.severity === severity);

  return (
    <>
      <PageHeader title="Alerts and Notifications" description="Alerts raised from monitoring data and validated predictions." />
      <div className="toolbar">
        <div className="segmented" role="group" aria-label="Filter by severity">
          {FILTERS.map((f) => (
            <button key={f} className={severity === f ? "is-on" : ""} aria-pressed={severity === f} onClick={() => setSeverity(f)}>
              {f[0].toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>
      </div>
      <EmailAlertSettings isDemo={isDemo} />
      {ackError && <p className="note note-error" role="alert">{ackError}</p>}
      <section className="panel">
        {rows.length === 0 ? (
          <EmptyState icon="bell" title="No alerts" />
        ) : (
          <ul className="alert-list">
            {rows.map((a) => (
              <li key={a.id} className={`alert-item sev-${a.severity}`}>
                <div className="alert-top">
                  <strong>{a.computer_id ?? "Lab"}</strong>
                  <StatusPill value={a.severity} />
                  <span className="muted small" title={formatTime(a.timestamp)}>{formatAge(a.timestamp, now)}</span>
                  {a.source === "demo" && <span className="tag tag-demo">Demo</span>}
                  {a.details?.simulated === true && <span className="tag tag-demo">Simulated</span>}
                </div>
                <p>{a.message}</p>
                {a.recommended_action && <p className="muted small">Recommended: {a.recommended_action}</p>}
                <button
                  className="btn btn-small"
                  disabled={isDemo || a.acknowledged}
                  onClick={() => acknowledge(a.id)}
                  title={isDemo ? "Acknowledging needs the backend (set VITE_DATA_MODE=live)" : undefined}
                >
                  {a.acknowledged ? "Acknowledged" : "Acknowledge"}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

export default Alerts;
