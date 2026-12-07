import { useLabData } from "../hooks/useLabData";
import { formatAge, isStale } from "../utils/status";
import { POLL_INTERVAL_MS } from "../context/labDataStore";
import Icon from "./common/Icon";
import { useAuth } from "../hooks/useAuth";

/** Top bar: data freshness, data mode and the administrator area. */
function Navbar({ onMenu }) {
  const { lastSuccess, error, refresh, now, isDemo, loading } = useLabData();
  const { user, logout } = useAuth();
  const stale = !loading && isStale(lastSuccess, now, (POLL_INTERVAL_MS / 1000) * 3);

  let freshness = "Loading…";
  let tone = "neutral";
  if (!loading && error && !lastSuccess) {
    freshness = "Backend unreachable";
    tone = "bad";
  } else if (!loading && stale) {
    freshness = `Data stale · last update ${formatAge(lastSuccess, now)}`;
    tone = "warn";
  } else if (lastSuccess) {
    freshness = `Updated ${formatAge(lastSuccess, now)}`;
    tone = "ok";
  }

  return (
    <header className="topbar">
      <button className="icon-btn menu-btn" onClick={onMenu} aria-label="Open navigation">
        <Icon name="menu" />
      </button>

      <div className="topbar-status">
        {isDemo && (
          <span className="mode-badge" title="No backend is connected. Values are demonstration data, not measurements.">
            Demo data
          </span>
        )}
        <span className={`freshness freshness-${tone}`} role="status" aria-live="polite">
          <span className="pill-dot" aria-hidden="true" />
          {freshness}
        </span>
        <button className="icon-btn" onClick={refresh} aria-label="Refresh now" title="Refresh now">
          <Icon name="refresh" size={16} />
        </button>
      </div>

      <div className="topbar-user">
        <span className="avatar" aria-hidden="true">{(user?.username ?? "A")[0].toUpperCase()}</span>
        <div>
          <p className="user-name">{user?.username ?? "Administrator"}</p>
          <p className="user-sub">{user ? "Administrator" : "Demo mode, no sign-in"}</p>
        </div>
        {user && (
          <button className="btn btn-ghost" onClick={logout}>Sign out</button>
        )}
      </div>
    </header>
  );
}

export default Navbar;
