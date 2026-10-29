# Preview and personal walk repair — 2026-10-29

## Root causes

- WorldView.build called createTeacherSprite(), which did not exist. Build stopped before creating me/marker/voxels; the subsequent animation loop repeatedly threw at me.visible. The editor swallowed the initial build exception and displayed its generic preview error.
- Personal walk/start reset/exit buttons had no click listeners.
- Previous city tests replaced the whole view with an empty stub and called walking-related helpers directly. They could not catch these integration failures.

## Changes

- Implemented the teacher/personal-walk label sprite using bundled Three.js and a canvas texture.
- Connected start/toggle, reset and exit buttons to toggleWalkMode.
- Ignore walking keys in editable fields and after editor disposal.
- Added actual-button-handler regression and full scene-build/frame regression using bundled Three.js (only GPU renderer replaced in that Node test).

## Verification

- node --test tests/city_world.test.cjs: 8/8 pass (2 new regressions).
- node --test tests/frontend.test.cjs tests/terrain.test.cjs: 16/16 pass.
- node --test --test-name-pattern='low-quality|keyboard' tests/stage6.test.cjs: 2/2 selected tests pass.
- node --check src/view.js and src/map-editor.js pass.
- Actual in-app browser at http://127.0.0.1:8766/map-lab.html: preview draws terrain/buildings, error notice hidden; walk button changes mode and camera, three D presses visibly shift scenery around the avatar; reset restores starting view; exit restores overview. Fresh tab reports zero console errors. Screenshots: preview-browser.jpg and walk-browser.jpg.
- This is an actual browser render, not a claim about Edge-specific graphics drivers, school Wi-Fi, or physical student devices. Full suite was not rerun after this narrow repair; relevant 26 tests passed.

No deployment or real classroom data changes. Earlier Antigravity work was preserved.
