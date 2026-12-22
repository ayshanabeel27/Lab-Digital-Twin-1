import { BrowserRouter, Route, Routes } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import { AuthProvider } from "./context/AuthContext";
import { LabDataProvider } from "./context/LabDataContext";
import { useAuth } from "./hooks/useAuth";
import Overview from "./pages/Overview";
import DigitalTwin from "./pages/DigitalTwin";
import Computers from "./pages/Computers";
import Occupancy from "./pages/Occupancy";
import Alerts from "./pages/Alerts";
import Environment from "./pages/Environment";
import Predictions from "./pages/Predictions";
import ExplainableAI from "./pages/ExplainableAI";
import Telemetry from "./pages/Telemetry";
import Reports from "./pages/Reports";
import Simulation from "./pages/Simulation";
import Login from "./pages/Login";
import SectionPlaceholder from "./pages/SectionPlaceholder";
import { PLACEHOLDERS } from "./config/placeholders";
import EmptyState from "./components/common/EmptyState";

function AppRoutes() {
  return (
    <LabDataProvider>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<Overview />} />
          <Route path="twin" element={<DigitalTwin />} />
          <Route path="computers" element={<Computers />} />
          <Route path="occupancy" element={<Occupancy />} />
          <Route path="alerts" element={<Alerts />} />
          <Route path="environment" element={<Environment />} />
          <Route path="telemetry" element={<Telemetry />} />
          <Route path="reports" element={<Reports />} />
          <Route path="simulation" element={<Simulation />} />
          <Route path="predictions" element={<Predictions />} />
          <Route path="explainability" element={<ExplainableAI />} />
          {Object.entries(PLACEHOLDERS).map(([path, props]) => (
            <Route key={path} path={path.slice(1)} element={<SectionPlaceholder {...props} />} />
          ))}
          <Route path="*" element={<EmptyState title="Page not found" />} />
        </Route>
      </Routes>
    </LabDataProvider>
  );
}

/** In live mode nothing is shown or fetched until an administrator signs in. */
function Gate() {
  const { status } = useAuth();
  if (status === "checking") return <p className="muted" style={{ padding: 24 }}>Checking sign-in…</p>;
  if (status === "signed_out") return <Login />;
  return <AppRoutes />;
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Gate />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
