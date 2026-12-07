# Frontend — Smart Computer Lab Digital Twin

React 19 + Vite + React Three Fiber dashboard and 3D digital twin.

## Run

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173
npm run lint
npm run build      # output in dist/
```

## Data mode

Copy `.env.example` to `.env.local` to change settings.

- `VITE_DATA_MODE=demo` (default): no backend needed. The app shows sample
  data from `src/services/demoData.js` with a "Demo data" badge and banner.
  These values are not measurements.
- `VITE_DATA_MODE=live`: the app calls the Flask REST API at
  `VITE_API_BASE_URL` (default `/api`, proxied to `VITE_DEV_API_TARGET`
  in development). The backend arrives in phase 3.

All pages read one shared snapshot (`src/context/LabDataContext.jsx`),
refreshed every 15 seconds, so cards, tables, alerts and 3D colours always
agree. The top bar shows when data was last updated and warns when it is stale.

## 3D model and PC mapping

`public/models/computer_lab.glb` holds 75 PC objects. The 11 registered
computers are mapped explicitly in `src/config/labLayout.js`:
Row 4 side B, the 5-PC row by the south wall (`Row4_PC_B_01`–`05`) → PC01–PC05,
then side A (`Row4_PC_A_01`–`06`) → PC06–PC11, each numbered from the west end.
All other PC objects are drawn as "not registered". Change the mapping only in that file.

Scene corrections applied in code (the GLB file is unchanged):

- Every object in the GLB is a unit cube whose scale holds half its intended
  size, so the model renders at half size around each object's centre
  (floating desks, walls covering half the room). The scene doubles each
  node's scale. Re-exporting from Blender with correct scales would remove
  the need for `GLB_SCALE_FIX`.
- The south wall is moved out 0.7 m so the front row has room for chairs.
- Chairs and monitor screens are placed on the correct side of each desk
  per row (`SEAT_SIDE` in `labLayout.js`).
- Walls are semi-transparent so they never hide the computers.

## Colours

PC colour = health (green healthy, yellow warning, red critical, grey
unreachable/unknown). The dot on a PC's label shows its state (idle, locked,
logged out, sleeping) separately, so a sleeping or logged-out PC is never
shown as failed. Rules live in `src/utils/status.js`.
