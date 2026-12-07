import { useMemo } from "react";
import { usePolling, useNow } from "../hooks/usePolling";
import { fetchLabSnapshot } from "../services/labService";
import { IS_DEMO } from "../services/api";
import { LabDataContext, POLL_INTERVAL_MS } from "./labDataStore";

/**
 * Single source of truth for every page: status cards, tables, alerts and the
 * 3D colours all read the same snapshot.
 */
export function LabDataProvider({ children }) {
  const { data, error, loading, lastSuccess, refresh } = usePolling(
    fetchLabSnapshot,
    POLL_INTERVAL_MS
  );
  const now = useNow(5000);

  const value = useMemo(
    () => ({
      computers: data?.computers ?? [],
      alerts: data?.alerts ?? [],
      environment: data?.environment ?? null,
      energy: data?.energy ?? null,
      error,
      loading,
      lastSuccess,
      refresh,
      now,
      isDemo: IS_DEMO,
    }),
    [data, error, loading, lastSuccess, refresh, now]
  );

  return <LabDataContext.Provider value={value}>{children}</LabDataContext.Provider>;
}
