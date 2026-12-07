import { apiRequest } from "./api";

export const login = (username, password) =>
  apiRequest("/auth/login", { method: "POST", body: { username, password } });
export const logout = () => apiRequest("/auth/logout", { method: "POST" });
export const fetchMe = () => apiRequest("/auth/me");
