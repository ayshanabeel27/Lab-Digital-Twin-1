/*
 * The 14 sections of the application. `phase` says which development phase
 * delivers live data for a section (see the Phase 1 plan); `adminOnly`
 * sections will be hidden until sign-in exists (Phase 3).
 */
export const NAV_GROUPS = [
  {
    title: "Monitor",
    items: [
      { path: "/", label: "Overview", icon: "grid", phase: 2 },
      { path: "/twin", label: "3D Digital Twin", icon: "cube", phase: 2 },
      { path: "/computers", label: "Computer Monitoring", icon: "monitor", phase: 2 },
      { path: "/occupancy", label: "Occupancy and Status", icon: "users", phase: 2 },
      { path: "/alerts", label: "Alerts", icon: "bell", phase: 2 },
    ],
  },
  {
    title: "Analyse",
    items: [
      { path: "/telemetry", label: "Telemetry Analytics", icon: "chart", phase: 6 },
      { path: "/environment", label: "Environment", icon: "thermo", phase: 5 },
      { path: "/energy", label: "Energy", icon: "bolt", phase: 5 },
      { path: "/predictions", label: "AI Failure Prediction", icon: "spark", phase: 7 },
      { path: "/explainability", label: "Explainable AI", icon: "info", phase: 7 },
      { path: "/simulation", label: "Simulation", icon: "flask", phase: 8 },
      { path: "/reports", label: "Reports and History", icon: "doc", phase: 9 },
    ],
  },
  {
    title: "Administer",
    items: [
      { path: "/backups", label: "Backups", icon: "db", phase: 9, adminOnly: true },
      { path: "/settings", label: "Admin Settings", icon: "gear", phase: 3, adminOnly: true },
    ],
  },
];

export const NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items);
