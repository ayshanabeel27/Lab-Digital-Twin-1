import { useCallback, useEffect, useMemo, useState } from "react";
import { IS_DEMO } from "../services/api";
import { fetchMe, login as apiLogin, logout as apiLogout } from "../services/auth";
import { AuthContext } from "./authStore";

/**
 * Administrator session. In demo mode there is no backend and no sign-in;
 * in live mode every page requires a signed-in administrator.
 */
export function AuthProvider({ children }) {
  const [state, setState] = useState({ status: IS_DEMO ? "demo" : "checking", user: null });

  useEffect(() => {
    if (IS_DEMO) return;
    let cancelled = false;
    fetchMe()
      .then((d) => !cancelled && setState({ status: "signed_in", user: d.user }))
      .catch(() => !cancelled && setState({ status: "signed_out", user: null }));
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (username, password) => {
    const d = await apiLogin(username, password);
    setState({ status: "signed_in", user: d.user });
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiLogout();
    } finally {
      setState({ status: "signed_out", user: null });
    }
  }, []);

  const value = useMemo(() => ({ ...state, login, logout }), [state, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
