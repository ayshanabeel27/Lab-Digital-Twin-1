/* Content for sections whose backend arrives in a later phase. */
export const PLACEHOLDERS = {
  "/telemetry": {
    title: "Telemetry Analytics",
    description: "CPU, RAM, disk, network and temperature history per computer.",
    phase: 6,
    needs: "Needs stored telemetry from the Windows agents (phase 4) and the history API (phase 3).",
    planned: ["CPU, RAM and temperature over time", "Disk and network I/O rates", "PC comparison", "Telemetry availability and data quality"],
  },
  "/energy": {
    title: "Energy Monitoring",
    description: "Measured power for PC01 and PC02 from the two PZEM-004T meters.",
    phase: 5,
    needs: "Needs the PZEM module revision and serial protocol confirmed before any collection code is written.",
    planned: ["Voltage, current, power, energy, frequency, power factor", "Measured vs estimated power with MAE, RMSE, MAPE", "Estimates for other PCs only if validated, and labelled as estimates"],
  },
  "/predictions": {
    title: "AI Failure Prediction",
    description: "Prototype risk scores from anomaly detection and transparent rules.",
    phase: 7,
    needs: "Needs real telemetry history in PostgreSQL. Results will be labelled as prototype risk scores, not failure probabilities.",
    planned: ["Risk score and level per PC", "Model version and features used", "Test cases TC11–TC20 with actual results"],
  },
  "/explainability": {
    title: "Explainable AI",
    description: "Why a computer received a warning or critical score.",
    phase: 7,
    needs: "Needs the prediction pipeline. Explanations will come from the actual rules or SHAP values, never written by hand.",
    planned: ["Most influential features and their direction", "Rule contributions for rule-based scores", "Data-quality and model-limitation warnings"],
  },
  "/simulation": {
    title: "Simulation and What-if Analysis",
    description: "Run hypothetical scenarios without touching real data.",
    phase: 8,
    needs: "Needs the prediction pipeline. Results will be stored only in simulation_runs and always labelled as simulated.",
    planned: ["Pick a PC and scenario, adjust parameters", "Baseline vs simulated risk and explanations", "Reset to the original scenario"],
  },
  "/reports": {
    title: "Reports and History",
    description: "Historical analytics, prediction and alert history.",
    phase: 9,
    needs: "Needs stored history from the backend.",
    planned: ["Active and idle periods", "Login, logout, sleep and wake events", "Prediction and alert history"],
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
