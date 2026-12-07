/*
 * Verified link between the Blender model (public/models/computer_lab.glb)
 * and the registered lab computers.
 *
 * Source of the mapping: Mariam, 7 Dec 2026 — "the first two small rows
 * combined will have 11 systems". In the GLB those are the two sides of Row 4:
 *   Row4_PC_B_01 … Row4_PC_B_05  (5 PCs, nearer the south wall)
 *   Row4_PC_A_01 … Row4_PC_A_06  (6 PCs, nearer the middle of the room)
 *
 * Numbering order, confirmed by Mariam on 7 Dec 2026: PC01 is the first
 * system of the first row. The 5-PC row comes first, numbered from its left
 * (west) end as seen from the south wall, then the 6-PC row from its left
 * end. Change it here only; every other part of the app reads this table.
 *
 * Every other PC object in the model (64 of them) is not registered and is
 * drawn as "not registered" in the 3D scene.
 */
export const PC_MESH_MAP = {
  Row4_PC_B_01: "PC01",
  Row4_PC_B_02: "PC02",
  Row4_PC_B_03: "PC03",
  Row4_PC_B_04: "PC04",
  Row4_PC_B_05: "PC05",
  Row4_PC_A_01: "PC06",
  Row4_PC_A_02: "PC07",
  Row4_PC_A_03: "PC08",
  Row4_PC_A_04: "PC09",
  Row4_PC_A_05: "PC10",
  Row4_PC_A_06: "PC11",
};

export const MESH_BY_PC = Object.fromEntries(
  Object.entries(PC_MESH_MAP).map(([mesh, pc]) => [pc, mesh])
);

export const REGISTERED_PC_IDS = Object.values(PC_MESH_MAP);

/** True for any object that is a computer in the GLB (registered or not). */
export function isPcMeshName(name) {
  return /^Row\d+_PC_[AB]_\d+$/.test(name ?? "");
}

/** Row4_PC_A_03 -> Row4_Desk_A_03 (names are paired one-to-one in the GLB). */
export function deskNameFor(pcMeshName) {
  return pcMeshName.replace("_PC_", "_Desk_");
}

/**
 * Which side of the desk the user sits on, per row and side.
 * +z is towards the south wall, -z towards the north wall; the middle of the
 * room is at z ≈ -4.5.
 *
 * Spec: in the shorter row the chairs face the middle of the lab, the next row
 * faces the opposite way, and rows face opposite to one another.
 *  - Row4 B (shortest, 5 PCs): user sits on the south side, facing north (the middle).
 *  - Row4 A: user sits on the north side, facing south (opposite).
 *  - Row2 and Row3 are back-to-back pairs with a cable channel between them,
 *    so side A users sit north and side B users sit south.
 *  - Row1 is a single row; its users sit on the south side, facing the north wall.
 *
 * "south" means the chair is on the +z side of the desk.
 */
export const SEAT_SIDE = {
  Row1_A: "south",
  Row2_A: "north",
  Row2_B: "south",
  Row3_A: "north",
  Row3_B: "south",
  Row4_A: "north",
  Row4_B: "south",
};

export function seatSideFor(pcMeshName) {
  const m = pcMeshName.match(/^(Row\d+)_PC_([AB])_/);
  return m ? SEAT_SIDE[`${m[1]}_${m[2]}`] ?? "south" : "south";
}

/**
 * In the GLB the south wall sits 0.29 m behind the Row 4 side-B desks, which
 * leaves no room for those users' chairs. The scene moves the south wall
 * outwards by this many metres and stretches the side walls and floor to
 * match. The GLB file itself is not changed.
 */
export const SOUTH_WALL_EXTENSION_M = 0.7;
