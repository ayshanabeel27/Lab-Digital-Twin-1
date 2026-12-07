/*
 * Thin HTTP client for the Flask backend. All database access goes through
 * these REST calls; the frontend never talks to PostgreSQL directly.
 *
 * VITE_DATA_MODE   "demo" (default until the backend exists) or "live"
 * VITE_API_BASE_URL defaults to "/api" (Vite proxies it to Flask in dev).
 */
export const DATA_MODE = (import.meta.env.VITE_DATA_MODE || "demo").toLowerCase();
export const IS_DEMO = DATA_MODE !== "live";
const BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api";

export class ApiError extends Error {
  constructor(message, status, body) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

export async function apiRequest(path, { method = "GET", body, signal } = {}) {
  let response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      signal,
      credentials: "include",
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError("Cannot reach the backend server.", 0);
  }

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      throw new ApiError("The backend returned an invalid response.", response.status);
    }
  }
  if (!response.ok) {
    const message = data?.error?.message || data?.message || `Request failed (${response.status}).`;
    throw new ApiError(message, response.status, data);
  }
  return data;
}
