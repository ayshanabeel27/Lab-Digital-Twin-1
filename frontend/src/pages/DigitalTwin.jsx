import { Suspense, lazy, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import PageHeader from "../components/common/PageHeader";
import ComputerDetails from "../components/ComputerDetails";
import TwinLegend from "../components/TwinLegend";
import EmptyState from "../components/common/EmptyState";
import { useLabData } from "../hooks/useLabData";
import { MESH_BY_PC, PC_MESH_MAP } from "../config/labLayout";
import { effectiveConnectivity, healthColor, stateIndicator } from "../utils/status";

// Three.js is large; load it only when this page opens.
const LabScene = lazy(() => import("../scenes/LabScene"));

function DigitalTwin() {
  const { computers, alerts, now, error, loading } = useLabData();
  const [params, setParams] = useSearchParams();
  const selectedPc = params.get("pc");
  const unregisteredMesh = selectedPc ? null : params.get("mesh");

  const byId = useMemo(() => Object.fromEntries(computers.map((c) => [c.computer_id, c])), [computers]);

  const pcVisuals = useMemo(() => {
    const out = {};
    for (const [mesh, pcId] of Object.entries(PC_MESH_MAP)) {
      const pc = byId[pcId];
      out[mesh] = {
        color: healthColor(pc, now),
        indicator: stateIndicator(pc, now),
        screenOn: effectiveConnectivity(pc, now) === "online" && pc?.status?.session_status !== "logged_out",
      };
    }
    return out;
  }, [byId, now]);

  const selectedMesh = selectedPc ? MESH_BY_PC[selectedPc] : unregisteredMesh;

  const handleSelect = (meshName) => {
    if (!meshName) return setParams({});
    const pcId = PC_MESH_MAP[meshName];
    setParams(pcId ? { pc: pcId } : { mesh: meshName });
  };

  return (
    <>
      <PageHeader
        title="3D Digital Twin"
        description="Drag to rotate, scroll to zoom, right-drag to pan. Click a computer to see its details. PC01–PC11 are the two sides of the front row (Row 4)."
      />
      <div className="twin-layout">
        <section className="panel twin-canvas" aria-label="3D view of the computer lab">
          {error && !computers.length && !loading ? (
            <EmptyState tone="error" icon="alert" title="Could not load computer status">
              {error.message}
            </EmptyState>
          ) : (
            <div className="canvas-box">
              <Suspense fallback={<div className="canvas-loading">Loading 3D model…</div>}>
                <LabScene pcVisuals={pcVisuals} selectedMesh={selectedMesh} onSelect={handleSelect} />
              </Suspense>
            </div>
          )}
          <TwinLegend />
        </section>

        {selectedPc ? (
          <ComputerDetails
            computer={byId[selectedPc]}
            alerts={alerts}
            now={now}
            onClose={() => handleSelect(null)}
          />
        ) : unregisteredMesh ? (
          <section className="panel details-panel">
            <h2 className="panel-title">Desk not registered</h2>
            <EmptyState icon="monitor" title={unregisteredMesh}>
              This desk is in the 3D model but is not one of the 11 registered computers
              (PC01–PC11), so no data is collected for it.
            </EmptyState>
          </section>
        ) : (
          <ComputerDetails computer={null} />
        )}
      </div>
    </>
  );
}

export default DigitalTwin;
