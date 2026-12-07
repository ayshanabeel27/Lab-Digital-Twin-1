import { useEffect, useMemo } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, useGLTF, Bounds, Html } from "@react-three/drei";
import * as THREE from "three";
import {
  PC_MESH_MAP,
  SOUTH_WALL_EXTENSION_M,
  deskNameFor,
  isPcMeshName,
  seatSideFor,
} from "../config/labLayout";
import { NOT_REGISTERED_COLOR, STATE_COLORS } from "../utils/status";

const MODEL_URL = "/models/computer_lab.glb";

/* ---------- Scene look ---------- */
const COLORS = {
  desk: "#eef0ec",
  wall: "#c9d3dc",
  floor: "#d9cdb6",
  chair: "#34495e",
  other: "#c4ccd4",
};
/*
 * Every object in computer_lab.glb is a unit cube (vertices at ±0.5) whose
 * node scale holds HALF its intended size (Blender's default cube is ±1).
 * As exported, every object is therefore half size around its own centre:
 * desks float 0.19 m above the floor, PCs float above their desks, and the
 * walls and floor cover only half the room, so desks stick out past them.
 * Doubling each node's scale restores the intended sizes (desk 0.60 × 0.75 ×
 * 0.50 m, room 18.1 × 9.0 m, walls 2.6 m) without moving anything. The GLB
 * file is not changed; re-exporting it from Blender with the right scale
 * would let this be set to 1.
 */
const GLB_SCALE_FIX = 2;
// Extra enlargement of the PC boxes around their base (1 = true size).
const PC_SCALE = 1;
const SCREEN_SIZE = 1.0; // screen width relative to the PC's width
const CHAIR_OFFSET = 0.17; // metres from the desk edge to the chair centre (Row3-B and Row4-A chairs sit back to back in a 0.7 m gap)
const SEAT_HEIGHT = 0.45;
const WALL_OPACITY = 0.35;
const HIGHLIGHT = new THREE.Color("#ff8a00");
const BLACK = new THREE.Color("#000000");
/* --------------------------------- */

function findPcRoot(object) {
  let current = object;
  while (current) {
    if (isPcMeshName(current.name)) return current;
    current = current.parent;
  }
  return null;
}

function classify(mesh) {
  const n = mesh.name.toLowerCase();
  if (findPcRoot(mesh)) return "pc";
  if (n.includes("desk")) return "desk";
  if (n.includes("wall")) return "wall";
  if (n.includes("floor")) return "floor";
  return "other";
}

/* Simple desktop picture for the monitor faces */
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
  g.fillStyle = "#0a1a40";
  g.fillRect(0, 144, 256, 16);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function makeFloorTexture(repeatX, repeatY) {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  g.fillStyle = "#e3d6bd";
  g.fillRect(0, 0, 128, 128);
  g.strokeStyle = "#cbbb9c";
  g.lineWidth = 2;
  g.strokeRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(repeatX, repeatY);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/**
 * Moves the south wall out so Row 4 side-B users have room for chairs, and
 * stretches the side walls and floor to keep the room closed.
 */
function extendRoomSouth(root, ext) {
  if (!ext) return;
  root.traverse((o) => {
    if (o.name === "Wall_South") o.position.z += ext;
    if (o.name === "Wall_East" || o.name === "Wall_West" || o.name === "Lab_Floor") {
      o.scale.z += ext; // unit-cube mesh: scale.z is the full length
      o.position.z += ext / 2;
    }
  });
}

/** Office chair placed on `side` ("north" = −z, "south" = +z) of a desk. */
function Chair({ deskBox, side }) {
  const c = deskBox.getCenter(new THREE.Vector3());
  const z = side === "south" ? deskBox.max.z + CHAIR_OFFSET : deskBox.min.z - CHAIR_OFFSET;
  // In local space the desk is at −z; rotate so that holds for both sides.
  const rotY = side === "south" ? 0 : Math.PI;
  return (
    <group position={[c.x, 0, z]} rotation={[0, rotY, 0]}>
      <mesh position={[0, SEAT_HEIGHT, 0]}>
        <boxGeometry args={[0.34, 0.05, 0.32]} />
        <meshStandardMaterial color={COLORS.chair} roughness={0.7} />
      </mesh>
      <mesh position={[0, SEAT_HEIGHT + 0.22, 0.15]}>
        <boxGeometry args={[0.34, 0.38, 0.04]} />
        <meshStandardMaterial color={COLORS.chair} roughness={0.7} />
      </mesh>
      <mesh position={[0, SEAT_HEIGHT / 2, 0]}>
        <cylinderGeometry args={[0.025, 0.025, SEAT_HEIGHT]} />
        <meshStandardMaterial color="#222" />
      </mesh>
      <mesh position={[0, 0.02, 0]}>
        <cylinderGeometry args={[0.16, 0.16, 0.03, 16]} />
        <meshStandardMaterial color="#222" />
      </mesh>
    </group>
  );
}

function LabModel({ pcVisuals, selectedMesh, onSelect }) {
  const { scene } = useGLTF(MODEL_URL);

  const { model, pcs, floor } = useMemo(() => {
    const clone = scene.clone(true);
    clone.traverse((o) => {
      if (o.isMesh) o.scale.multiplyScalar(GLB_SCALE_FIX);
    });
    extendRoomSouth(clone, SOUTH_WALL_EXTENSION_M);
    clone.updateMatrixWorld(true);

    const roots = new Map();
    const desks = new Map();
    clone.traverse((child) => {
      if (isPcMeshName(child.name)) roots.set(child.name, child);
      if (/_Desk_/.test(child.name)) desks.set(child.name, child);
    });

    // Scale each PC around its base centre so it stays on its desk.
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
      root.position.add(
        anchor.sub(
          new THREE.Vector3((after.min.x + after.max.x) / 2, after.min.y, (after.min.z + after.max.z) / 2)
        )
      );
    });
    clone.updateMatrixWorld(true);

    clone.traverse((child) => {
      if (!child.isMesh) return;
      const kind = classify(child);
      const registered = kind === "pc" && PC_MESH_MAP[findPcRoot(child).name];
      const faded = (kind === "pc" && !registered) || kind === "wall";
      child.material = new THREE.MeshStandardMaterial({
        color: kind === "pc" ? NOT_REGISTERED_COLOR : COLORS[kind],
        roughness: kind === "pc" ? 0.45 : 0.85,
        metalness: kind === "pc" ? 0.2 : 0,
        // Walls are see-through so they enclose the room without hiding the
        // computers from any camera angle.
        transparent: faded,
        opacity: kind === "wall" ? WALL_OPACITY : faded ? 0.45 : 1,
        depthWrite: kind !== "wall",
      });
    });

    const floorObj = clone.getObjectByName("Lab_Floor");
    const floorBox = new THREE.Box3().setFromObject(floorObj ?? clone);

    const pcList = Array.from(roots.entries()).map(([name, root]) => {
      const desk = desks.get(deskNameFor(name));
      return {
        name,
        pcId: PC_MESH_MAP[name] ?? null,
        box: new THREE.Box3().setFromObject(root),
        deskBox: desk ? new THREE.Box3().setFromObject(desk) : null,
        side: seatSideFor(name),
      };
    });

    return { model: clone, pcs: pcList, floor: floorBox };
  }, [scene]);

  const screenTexture = useMemo(() => makeScreenTexture(), []);
  const floorSize = floor.getSize(new THREE.Vector3());
  const floorCenter = floor.getCenter(new THREE.Vector3());
  const floorTexture = useMemo(
    () => makeFloorTexture(floorSize.x / 1.2, floorSize.z / 1.2),
    [floorSize.x, floorSize.z]
  );

  // Apply health colours and the selection highlight to the PC materials.
  useEffect(() => {
    model.traverse((child) => {
      if (!child.isMesh) return;
      const root = findPcRoot(child);
      if (!root) return;
      const visual = pcVisuals[root.name];
      if (visual) child.material.color.set(visual.color);
      const selected = root.name === selectedMesh;
      child.material.emissive.copy(selected ? HIGHLIGHT : BLACK);
      child.material.emissiveIntensity = selected ? 0.6 : 0;
    });
  }, [model, pcVisuals, selectedMesh]);

  return (
    <>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[floorCenter.x, floor.max.y + 0.002, floorCenter.z]}>
        <planeGeometry args={[floorSize.x, floorSize.z]} />
        <meshStandardMaterial map={floorTexture} roughness={0.8} />
      </mesh>

      <primitive
        object={model}
        onClick={(event) => {
          event.stopPropagation();
          const root = findPcRoot(event.object);
          if (root) onSelect(root.name);
        }}
        onPointerOver={(event) => {
          event.stopPropagation();
          if (findPcRoot(event.object)) document.body.style.cursor = "pointer";
        }}
        onPointerOut={() => (document.body.style.cursor = "auto")}
      />

      {pcs.map(({ name, pcId, box, deskBox, side }) => {
        const c = box.getCenter(new THREE.Vector3());
        const s = box.getSize(new THREE.Vector3());
        const w = s.x * SCREEN_SIZE;
        const h = s.y * 0.62;
        const z = side === "south" ? box.max.z + 0.003 : box.min.z - 0.003;
        const visual = pcVisuals[name];
        return (
          <group key={name}>
            <mesh position={[c.x, box.min.y + s.y * 0.55, z]} rotation={[0, side === "south" ? 0 : Math.PI, 0]}>
              <planeGeometry args={[w * 0.9, h]} />
              <meshBasicMaterial
                map={pcId && visual?.screenOn ? screenTexture : null}
                color={pcId && visual?.screenOn ? "#ffffff" : "#11161d"}
              />
            </mesh>
            {deskBox && <Chair deskBox={deskBox} side={side} />}
            {pcId && (
              <Html position={[c.x, box.max.y + 0.18, c.z]} center distanceFactor={9} zIndexRange={[10, 0]}>
                <div className={`pc-tag ${name === selectedMesh ? "is-selected" : ""}`}>
                  <span className="pc-tag-dot" style={{ background: visual?.color }} />
                  {pcId}
                  {visual?.indicator && (
                    <span
                      className="pc-tag-state"
                      style={{ background: STATE_COLORS[visual.indicator] }}
                      title={visual.indicator}
                    />
                  )}
                </div>
              </Html>
            )}
          </group>
        );
      })}
    </>
  );
}

/**
 * pcVisuals: { [meshName]: { color, indicator, screenOn } } for registered PCs.
 * selectedMesh: mesh name of the selected PC, or null.
 * onSelect(meshName | null)
 */
function LabScene({ pcVisuals, selectedMesh, onSelect }) {
  return (
    <Canvas
      camera={{ position: [9, 11, 9], fov: 45, near: 0.1, far: 200 }}
      style={{ background: "#e7ecf1" }}
      onPointerMissed={() => onSelect(null)}
    >
      <ambientLight intensity={0.65} />
      <hemisphereLight args={["#ffffff", "#b9a98a", 0.8]} />
      <directionalLight position={[10, 15, 10]} intensity={1.3} />
      <directionalLight position={[-10, 10, -10]} intensity={0.6} />

      <Bounds fit clip observe margin={0.95}>
        <LabModel pcVisuals={pcVisuals} selectedMesh={selectedMesh} onSelect={onSelect} />
      </Bounds>

      <OrbitControls makeDefault enableDamping maxPolarAngle={Math.PI / 2.05} />
    </Canvas>
  );
}

useGLTF.preload(MODEL_URL);

export default LabScene;
