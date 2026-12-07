import { createContext } from "react";

/** Polling interval for the dashboard. Kept modest for the Raspberry Pi. */
export const POLL_INTERVAL_MS = 15000;

export const LabDataContext = createContext(null);
