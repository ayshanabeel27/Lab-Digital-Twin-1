import { useEffect, useState } from "react";
import { fetchAlertEmailSettings, saveAlertEmailRecipients, sendTestAlertEmail } from "../services/labService";

/* Who receives alert e-mails. The list is stored on the server; the mail
   account itself (SMTP) is set in backend/.env on the Pi. */
function EmailAlertSettings({ isDemo }) {
  const [settings, setSettings] = useState(null);
  const [recipients, setRecipients] = useState([]);
  const [draft, setDraft] = useState("");
  const [status, setStatus] = useState(null); // { tone: "ok" | "error", text }
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (isDemo) return;
    fetchAlertEmailSettings()
      .then((s) => {
        setSettings(s);
        setRecipients(s.recipients);
      })
      .catch((err) => setStatus({ tone: "error", text: err.message }));
  }, [isDemo]);

  const run = async (action, okText) => {
    setBusy(true);
    setStatus(null);
    try {
      const result = await action();
      if (result?.recipients) {
        setSettings(result);
        setRecipients(result.recipients);
      }
      setStatus({ tone: "ok", text: typeof okText === "function" ? okText(result) : okText });
      return true;
    } catch (err) {
      setStatus({ tone: "error", text: err.message });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const add = async (e) => {
    e.preventDefault();
    const address = draft.trim();
    if (!address) return;
    if (await run(() => saveAlertEmailRecipients([...recipients, address]), `Added ${address}.`)) setDraft("");
  };
  const remove = (address) =>
    run(() => saveAlertEmailRecipients(recipients.filter((r) => r !== address)), `Removed ${address}.`);
  const test = () => run(sendTestAlertEmail, (r) => `Test e-mail sent to ${r.sent_to.join(", ")}.`);

  return (
    <section className="panel email-settings">
      <div className="panel-head">
        <h2 className="panel-title">E-mail alerts</h2>
        {settings && (
          <span className="muted small">
            {settings.smtp_configured ? `Sent from ${settings.sender}` : "Mail account not set up on the Pi yet"}
          </span>
        )}
      </div>
      {isDemo ? (
        <p className="muted small">Available when the dashboard is connected to the backend.</p>
      ) : (
        <>
          <p className="muted small">
            New {settings?.min_severity === "critical" ? "critical" : "warning and critical"} alerts are e-mailed to:
          </p>
          {recipients.length === 0 ? (
            <p className="muted small">No addresses yet, so no e-mails are sent.</p>
          ) : (
            <ul className="recipient-list">
              {recipients.map((r) => (
                <li key={r}>
                  <span>{r}</span>
                  <button className="btn btn-ghost btn-small" disabled={busy} onClick={() => remove(r)} aria-label={`Remove ${r}`}>
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
          <form className="recipient-form" onSubmit={add}>
            <label className="field">
              <span>Add an address</span>
              <input type="email" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="name@example.com" />
            </label>
            <button className="btn btn-primary" type="submit" disabled={busy || !draft.trim()}>Add</button>
            <button className="btn" type="button" disabled={busy || !recipients.length || !settings?.smtp_configured} onClick={test}>
              Send test e-mail
            </button>
          </form>
        </>
      )}
      {status && (
        <p className={`note ${status.tone === "error" ? "note-error" : "note-ok"}`} role={status.tone === "error" ? "alert" : "status"}>
          {status.text}
        </p>
      )}
    </section>
  );
}

export default EmailAlertSettings;
