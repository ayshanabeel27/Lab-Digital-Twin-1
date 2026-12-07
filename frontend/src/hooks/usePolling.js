import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Calls `load({ signal })` now and then every `intervalMs`.
 * Keeps the last good data when a refresh fails, and reports the error and
 * the time of the last successful update so the UI can flag stale data.
 */
export function usePolling(load, intervalMs) {
  const [state, setState] = useState({
    data: null,
    error: null,
    loading: true,
    lastSuccess: null,
  });
  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  }, [load]);

  const run = useCallback(async (signal) => {
    try {
      const data = await loadRef.current({ signal });
      if (signal?.aborted) return;
      setState({ data, error: null, loading: false, lastSuccess: new Date().toISOString() });
    } catch (error) {
      if (error.name === "AbortError") return;
      setState((s) => ({ ...s, error, loading: false }));
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    run(controller.signal);
    const id = setInterval(() => run(controller.signal), intervalMs);
    return () => {
      controller.abort();
      clearInterval(id);
    };
  }, [run, intervalMs]);

  const refresh = useCallback(() => run(), [run]);
  return { ...state, refresh };
}

/** Re-renders every `ms` so "x seconds ago" and stale checks stay current. */
export function useNow(ms = 5000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(id);
  }, [ms]);
  return now;
}
