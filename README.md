# Toyota Cassette Inspector — front-end prototype

Vanilla HTML, CSS and JavaScript interface with a Three.js 3D viewer.

## Run

1. Open a terminal in this folder.
2. Run `python -m http.server 8000` (or `py -m http.server 8000` on Windows).
3. Visit `http://localhost:8000` in a modern browser with internet access (Three.js loads from a CDN).

## Demo workflow

1. Select **Scanner Setup** → **Initialize Demo Scanner** → **Calibrate Demo Scanner**.
2. Return to **Inspection Dashboard**, choose a master, enter a cassette ID, and select Pass/Fail/Random demo condition.
3. Click **Run Demo Inspection** to render critical points and calculate Euclidean XYZ deviation in millimeters.
4. Create more masters in **Master Library**; inspect history and export CSV from **Inspection History**.

## STL upload

On **Inspection Dashboard**, click **Upload STL** below the 3D viewer, choose a binary or ASCII `.stl` file, then rotate with the mouse and zoom with the wheel. **Reset view** refits the STL. **Show demo cassette** returns to the original mock-up. The uploaded model stays in browser memory; it is not sent to a server or saved to the master library. STL files do not inherently specify measurement units, so the displayed dimensions are in model units. Loading an STL does **not** run dimensional validation or provide critical points.

## Scope and limitations

- This is front-end-only simulated equipment. No scanner SDK, CAD geometry, alignment, authentication, or manufacturing traceability is implemented.
- Six fixed demo reference coordinates are copied into each newly created master. They are **not scanned measurements**.
- The ±0.50 mm threshold is demonstrated using 3D Euclidean point displacement after *assumed* alignment. A real system requires defined coordinate frames, registration, uncertainty analysis, approved GD&T checks, and a validated backend.
- Master/inspection records are in this browser's `localStorage`, not a shared production database. Scanner readiness intentionally resets on reload.
- A production implementation should replace `inspect()` simulation with a backend call, and use approved scanner/CAD data in `drawModel()`.
