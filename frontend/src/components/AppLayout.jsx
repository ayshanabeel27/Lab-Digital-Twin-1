import { useState } from "react";
import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar";
import Navbar from "./Navbar";
import { useLabData } from "../hooks/useLabData";

function AppLayout() {
  const [menuOpen, setMenuOpen] = useState(false);
  const { isDemo } = useLabData();

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">Skip to content</a>
      <Sidebar open={menuOpen} onNavigate={() => setMenuOpen(false)} />
      {menuOpen && <div className="scrim" onClick={() => setMenuOpen(false)} aria-hidden="true" />}
      <div className="app-main">
        <Navbar onMenu={() => setMenuOpen(true)} />
        {isDemo && (
          <div className="demo-banner" role="note">
            <strong>Demonstration mode.</strong> No backend is connected yet, so the computer
            statuses below are sample values for testing the interface. They are not
            measurements from the lab.
          </div>
        )}
        <main id="main" className="page">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export default AppLayout;
