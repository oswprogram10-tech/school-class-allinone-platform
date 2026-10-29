# City workspace — 2026-10-29

## Implemented

- Rebuilt map-lab as a full-height 3D workspace with dark bottom toolbar, contextual option panel, camera controls, active tool label and brief instructions.
- Separate map generation/save dialog with existing seed, size, build mode, terrain controls, JSON export/import and diagnostics. Existing editors/inputs are reparented instead of duplicating state. All editor-owned controls remain within the editor root so fill/render/undo continue finding them.
- Roads: straight, curve, freehand, grid, parallel, circular and delete choices; width/elevation/snapping options.
- Assets: existing library search/category/pagination feeds selection cards. Terrain picking uses actual Three.js terrain triangles. A translucent footprint and loaded GLB preview appear on the scene; roads show a width ribbon. Placement delegates to the existing validation/commit path.
- Contextual terrain brush controls, walking mode, optional advanced legacy/2D/entry/process controls.
- Camera orbit in browse/Alt-drag, right/middle drag to pan, wheel zoom. R rotates assets; Esc returns to browse. Closing a panel preserves the selected tool; reopening the same dock category toggles its panel.
- Responsive narrow-screen panel/dock and modal focus trap. Toasts fade after a brief interval.
- Fixed pre-existing roadside alignment sign error discovered while testing: building centers were offset toward the road rather than outside it. Both sides now respect road half-width + setback + footprint half-depth.

## Verification

- 32 selected tests passed: city_world (9), terrain (13), roads_and_assets (7), frontend (3).
- 2 selected Stage 6 tests passed (quality/keyboard). Syntax checks passed for view.js, map-editor.js and map-lab.js.
- Real in-app browser: opened generation dialog, applied nature mode, installed straight and 3-click curved roads on 3D terrain, installed freehand road by dragging, placed GLB houses beside a road, orbited and zoomed the camera, started/moved/exited walking mode, undo/redo, JSON export then import. Fresh final tab had zero error console messages.
- Narrow viewport: contextual panel closed while retaining the active asset tool. Desktop screenshot: workspace-desktop.jpg. Reference image used only as layout inspiration, with original controls and styling.

## Scope and remaining limits

The new shell is on map-lab.html (the standalone workshop). The embedded teacher editor keeps its existing shell; it shares the corrected scene/placement methods. Advanced control-point/river editing remains available in the retained 2D panel. No new city simulation/traffic/economy or automatic city zoning is implemented. Model thumbnails in cards are category icons; the actual GLB is previewed in the scene as it loads. Full suite was not repeated after the UI changes; the relevant 34 checks and direct browser flows above passed. No deployment, package installation or real classroom data modification.
