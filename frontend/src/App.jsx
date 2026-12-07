import { BrowserRouter, Route, Routes } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import { LabDataProvider } from "./context/LabDataContext";
import Overview from "./pages/Overview";
import DigitalTwin from "./pages/DigitalTwin";
import Computers from "./pages/Computers";
import Occupancy from "./pages/Occupancy";
import Alerts from "./pages/Alerts";
import SectionPlaceholder from "./pages/SectionPlaceholder";
import { PLACEHOLDERS } from "./config/placeholders";
import EmptyState from "./components/common/EmptyState";

function App() {
  return (
    <BrowserRouter>
      <LabDataProvider>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<Overview />} />
            <Route path="twin" element={<DigitalTwin />} />
            <Route path="computers" element={<Computers />} />
            <Route path="occupancy" element={<Occupancy />} />
            <Route path="alerts" element={<Alerts />} />
            {Object.entries(PLACEHOLDERS).map(([path, props]) => (
              <Route key={path} path={path.slice(1)} element={<SectionPlaceholder {...props} />} />
            ))}
            <Route path="*" element={<EmptyState title="Page not found" />} />
          </Route>
        </Routes>
      </LabDataProvider>
    </BrowserRouter>
  );
}

export default App;
