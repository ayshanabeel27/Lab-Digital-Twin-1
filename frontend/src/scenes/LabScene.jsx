import { useEffect, useMemo, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, useGLTF, Bounds, Html } from "@react-three/drei";
import * as THREE from "three";

/* ---------- Tweak these to match your model ---------- */
const COLORS = {
  pc: "#2b3038",
  desk: "#f2f2ee",
  wall: "#2f8f8a",
  chair: "#1f8a4c",
  other: "#d8dde3",
};
const PC_SCALE = 1.8;       // makes each system larger (try 1.5 to 2.5)
const SCREEN_SIZE = 1.1;    // screen width relative to the PC's width
const SHOW_CHAIRS = true;
const CHAIR_SCALE = 0.5;    // makes chairs smaller (try 0.4 to 0.7)
const CHAIR_GAP = 0.45;     // distance of the chair from the PC front
const SCREEN_AXIS = "z";    // "z", "-z", "x" or "-x"
/* ----------------------------------------------------- */

const HIGHLIGHT_COLOR = new THREE.Color("#ff9800");

function findComputerRoot(object) {
  let current = object;
  while (current) {
    if (current.name && current.name.includes("_PC_")) return current;
    current = current.parent;
  }
  return null;
}

function getLabel(name) {
  const match = name.match(/PC_?0*(\d+)/i);
  return match ? `PC${match[1].padStart(2, "0")}` : name;
}

/* Fake desktop image for the monitors */
function makeScreenTexture() {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 160;
  const g = c.getContext("2d");
  const grad = g.createLinearGradient(0, 0, 256, 160);
  grad.addColorStop(0, "#1e5fd8");
  grad.addColorStop(1, "#0b2a6f");
  g.fillStyle = grad;
  g.fillRect(0, 0, 256, 160);
  g.fillStyle = "#e8eef9";
  g.fillRect(40, 25, 120, 80);
  g.fillStyle = "#2b6cf0";
  g.fillRect(40, 25, 120, 12);
  g.fillStyle = "#0a1a40";
  g.fillRect(0, 144, 256, 16);
  g.fillStyle = "#4da3ff";
  g.fillRect(6, 147, 12, 10);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/* Beige tiled floor */
function makeFloorTexture(repeatX, repeatY) {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d");
  g.fillStyle = "#e3d3b8";
  g.fillRect(0, 0, 256, 256);
  g.strokeStyle = "#c9b896";
  g.lineWidth = 3;
  g.strokeRect(0, 0, 256, 256);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(repeatX, repeatY);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function classify(mesh, modelBox, modelSize) {
  const root = findComputerRoot(mesh);
  if (root) return "pc";

  const n = (mesh.name + " " + (mesh.parent?.name || "")).toLowerCase();
  if (n.includes("chair")) return "chair";
  if (n.includes("desk") || n.includes("table")) return "desk";
  if (n.includes("wall")) return "wall";

  // Fall back to shape/size
  const b = new THREE.Box3().setFromObject(mesh);
  const s = b.getSize(new THREE.Vector3());
  const tall = s.y > modelSize.y * 0.5;
  const thin = Math.min(s.x, s.z) < Math.max(s.x, s.z) * 0.15;
  if (tall && thin) return "wall";
  if (s.y < modelSize.y * 0.35 && Math.max(s.x, s.z) > modelSize.x * 0.08)
    return "desk";
  return "other";
}

function LabModel({ selectedName, onComputerClick }) {
  const { scene } = useGLTF("/models/computer_lab.glb");
  const [labelPos, setLabelPos] = useState(null);

  const { model, pcBoxes, floor } = useMemo(() => {
    const clone = scene.clone(true);
    clone.updateMatrixWorld(true);

    const modelBox = new THREE.Box3().setFromObject(clone);
    const modelSize = modelBox.getSize(new THREE.Vector3());

    // 1. Collect each PC root once
    const roots = new Map();
    clone.traverse((child) => {
      const root = findComputerRoot(child);
      if (root && !roots.has(root.name)) roots.set(root.name, root);
    });

    // 2. Scale each PC up around its base centre, so it stays on its desk
    roots.forEach((root) => {
      const before = new THREE.Box3().setFromObject(root);
      const anchor = new THREE.Vector3(
        (before.min.x + before.max.x) / 2,
        before.min.y,
        (before.min.z + before.max.z) / 2
      );
      root.scale.multiplyScalar(PC_SCALE);
      root.updateMatrixWorld(true);
      const after = new THREE.Box3().setFromObject(root);
      const newAnchor = new THREE.Vector3(
        (after.min.x + after.max.x) / 2,
        after.min.y,
        (after.min.z + after.max.z) / 2
      );
      root.position.add(anchor.sub(newAnchor));
    });
    clone.updateMatrixWorld(true);

    // 3. Colour everything
    clone.traverse((child) => {
      if (!child.isMesh) return;
      const kind = classify(child, modelBox, modelSize);
      child.material = new THREE.MeshStandardMaterial({
        color: COLORS[kind],
        roughness: kind === "pc" ? 0.4 : 0.8,
        metalness: kind === "pc" ? 0.3 : 0,
        side: THREE.DoubleSide,
      });
    });

    // 4. Final boxes for screens and chairs
    const boxes = Array.from(roots.entries()).map(([name, root]) => [
      name,
      new THREE.Box3().setFromObject(root),
    ]);

    return {
      model: clone,
      pcBoxes: boxes,
      floor: { box: modelBox, size: modelSize },
    };
  }, [scene]);

  const screenTexture = useMemo(() => makeScreenTexture(), []);
  const floorTexture = useMemo(
    () => makeFloorTexture(floor.size.x / 2, floor.size.z / 2),
    [floor]
  );

  // Highlight selected PC
  useEffect(() => {
    let selectedRoot = null;
    model.traverse((child) => {
      if (!child.isMesh) return;
      const root = findComputerRoot(child);
      const isSelected = root && root.name === selectedName;
      if (isSelected) selectedRoot = root;
      child.material.emissive.copy(
        isSelected ? HIGHLIGHT_COLOR : new THREE.Color("#000000")
      );
      child.material.emissiveIntensity = isSelected ? 0.8 : 0;
    });

    if (selectedRoot) {
      const box = new THREE.Box3().setFromObject(selectedRoot);
      const c = box.getCenter(new THREE.Vector3());
      setLabelPos([c.x, box.max.y + 0.3, c.z]);
    } else {
      setLabelPos(null);
    }
  }, [selectedName, model]);

  // Screen position/rotation for each PC
  const screenPlacement = (box) => {
    const c = box.getCenter(new THREE.Vector3());
    const s = box.getSize(new THREE.Vector3());
    const y = box.min.y + s.y * 0.65;
    const w = Math.max(s.x, s.z) * SCREEN_SIZE;
    const h = w * 0.6;
    const e = 0.02;
    switch (SCREEN_AXIS) {
      case "-z": return { pos: [c.x, y, box.min.z - e], rot: [0, Math.PI, 0], w, h };
      case "x":  return { pos: [box.max.x + e, y, c.z], rot: [0, Math.PI / 2, 0], w, h };
      case "-x": return { pos: [box.min.x - e, y, c.z], rot: [0, -Math.PI / 2, 0], w, h };
      default:   return { pos: [c.x, y, box.max.z + e], rot: [0, 0, 0], w, h };
    }
  };

  return (
    <>
      {/* Tiled floor */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[
          (floor.box.min.x + floor.box.max.x) / 2,
          floor.box.min.y - 0.02,
          (floor.box.min.z + floor.box.max.z) / 2,
        ]}
      >
        <planeGeometry args={[floor.size.x * 1.3, floor.size.z * 1.3]} />
        <meshStandardMaterial map={floorTexture} roughness={0.6} />
      </mesh>

      <primitive
        object={model}
        onClick={(event) => {
          event.stopPropagation();
          const root = findComputerRoot(event.object);
          if (root) onComputerClick(root.name);
        }}
        onPointerOver={(event) => {
          event.stopPropagation();
          if (findComputerRoot(event.object)) document.body.style.cursor = "pointer";
        }}
        onPointerOut={() => (document.body.style.cursor = "auto")}
      />

      {/* Monitor screens + chairs */}
      {pcBoxes.map(([name, box]) => {
        const { pos, rot, w, h } = screenPlacement(box);
        const c = box.getCenter(new THREE.Vector3());
        return (
          <group key={name}>
            <mesh position={pos} rotation={rot}>
              <planeGeometry args={[w, h]} />
              <meshBasicMaterial map={screenTexture} />
            </mesh>

            {SHOW_CHAIRS && (
              <group
                scale={CHAIR_SCALE}
                position={[c.x, box.min.y + 0.4 * CHAIR_SCALE, box.max.z + CHAIR_GAP]}
              >
                <mesh>
                  <boxGeometry args={[0.6, 0.1, 0.6]} />
                  <meshStandardMaterial color={COLORS.chair} />
                </mesh>
                <mesh position={[0, 0.35, 0.3]}>
                  <boxGeometry args={[0.6, 0.6, 0.08]} />
                  <meshStandardMaterial color={COLORS.chair} />
                </mesh>
                <mesh position={[0, -0.2, 0]}>
                  <cylinderGeometry args={[0.04, 0.04, 0.4]} />
                  <meshStandardMaterial color="#222" />
                </mesh>
              </group>
            )}
          </group>
        );
      })}

      {labelPos && selectedName && (
        <Html position={labelPos} center distanceFactor={12}>
          <div
            style={{
              background: "#1e293b",
              color: "#fff",
              padding: "4px 10px",
              borderRadius: "6px",
              fontSize: "14px",
              fontWeight: 600,
              whiteSpace: "nowrap",
              pointerEvents: "none",
            }}
          >
            {getLabel(selectedName)}
          </div>
        </Html>
      )}
    </>
  );
}

function LabScene({ onComputerClick, selectedComputer, onClear }) {
  const [internalSelected, setInternalSelected] = useState(null);
  const selectedName =
    selectedComputer !== undefined ? selectedComputer : internalSelected;

  const handleClick = (name) => {
    setInternalSelected(name);
    onComputerClick?.(name);
  };

  return (
    <Canvas
      camera={{ position: [12, 12, 12], fov: 50, near: 0.1, far: 1000 }}
      style={{ background: "#dfe6ee" }}
      onPointerMissed={() => {
        setInternalSelected(null);
        onClear?.();
      }}
    >
      <ambientLight intensity={0.7} />
      <hemisphereLight args={["#ffffff", "#b9a98a", 0.9]} />
      <directionalLight position={[10, 15, 10]} intensity={1.4} />
      <directionalLight position={[-10, 10, -10]} intensity={0.7} />

      <Bounds fit clip observe margin={1.2}>
        <LabModel selectedName={selectedName} onComputerClick={handleClick} />
      </Bounds>

      <OrbitControls makeDefault enableDamping />
    </Canvas>
  );
}

export default LabScene;