import { useContext } from "react";
import { LabDataContext } from "../context/labDataStore";

export function useLabData() {
  const ctx = useContext(LabDataContext);
  if (!ctx) throw new Error("useLabData must be used inside <LabDataProvider>");
  return ctx;
}
