/* Content for sections whose backend arrives in a later phase. */
export const PLACEHOLDERS = {
  "/simulation": {
    title: "Simulation and What-if Analysis",
    description: "Run hypothetical scenarios without touching real data.",
    phase: 8,
    needs: "Needs the prediction pipeline. Results will be stored only in simulation_runs and always labelled as simulated.",
    planned: ["Pick a PC and scenario, adjust parameters", "Baseline vs simulated risk and explanations", "Reset to the original scenario"],
  },
  "/backups": {
    title: "Backup Management",
    description: "PostgreSQL backups every 30 days, with verification. Administrator only.",
    phase: 9,
    needs: "Needs the backend, the database and administrator sign-in.",
    planned: ["Backup history with size and verification status", "Run a manual backup", "Restore procedure"],
  },
  "/settings": {
    title: "Admin Settings",
    description: "Computer registration, thresholds and agent health. Administrator only.",
    phase: 3,
    needs: "Needs the backend and administrator sign-in.",
    planned: ["Register and enable computers", "Idle, heartbeat and alert thresholds", "Agent and system health"],
  },
};
