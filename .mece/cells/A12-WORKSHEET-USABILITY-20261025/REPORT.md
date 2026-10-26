# A12-WORKSHEET-USABILITY-20261025 — implementation report

Date: 2026-10-25
Cell: `A12-WORKSHEET-USABILITY-20261025`
Result: **완료** for the in-browser worksheet navigation/zoom/touch/keyboard
scope. Browser PDF.js, touch, and physical keyboard behaviour remain
**unverified**.

## 1. Scope delivered

The local worksheet annotation workspace now supports:

- multi-page navigation (previous/next page, page indicator);
- zoom from **0.5× to 3.0×** with reset;
- tap/pen annotation via pointer events;
- pinch zoom on touch devices;
- keyboard paging and zoom (ignored while typing in a field);
- annotations that stay **normalized (0..1)** and re-render on the correct page
  after paging and zooming;
- local PDF rendering with no server rendering and no upload.

## 2. Files

- `학생용_프로그램/worksheet.html` — page/zoom controls, accessible labels.
- `학생용_프로그램/worksheet.js` — page state, fit scale, zoom multiplier,
  pointer/touch/pinch/keyboard handlers, normalized overlay geometry.
- `학생용_프로그램/worksheet.css` — control layout.
- Tests: `tests/test_stage6_ui_assets.js` (A12 cases). There is intentionally no
  separate `test_worksheet_ui.js`; the existing stage-6 asset suite owns these
  checks.

## 3. Behaviour details

- Zoom multiplies the fit scale (`fitScale * zoom`) rather than replacing it, so
  the page stays fitted at 1.0× and the 0.5–3.0 range is meaningful on any
  container size.
- Page changes reset neither annotations nor the normalized position; an
  annotation is keyed by page and drawn with normalized coordinates.
- Pointer events cover mouse, touch, and pen; touch-action is configured so a
  drag draws rather than scrolling the page.
- Keyboard handlers ignore events when the focus is an input/textarea/select.
- Annotations still go through the existing `worksheet-annotations`,
  `worksheet-annotation-save`, and `worksheet-annotation-delete` server actions;
  student/teacher visibility and permission checks are unchanged.
- The PDF/image bytes stay in the browser. No OCR, handwriting recognition,
  export, external upload, or conflict editing was added.

## 4. Verification

- `python -B -m unittest discover -s tests -p test_essay_extensions.py`:
  **25 OK**, including
  `test_worksheet_annotations_preserve_normalized_position_and_visibility` and
  `test_a12_multipage_pdf_and_image_keep_per_page_normalized_annotations`.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **54 OK**, including
  `test_a12_multipage_pdf_and_image_annotations_stay_normalized` with a synthetic
  3-page PDF and a synthetic PNG.
- `node --test tests/test_stage6_ui_assets.js`: **7 pass**, of which three are
  A12:
  - the worksheet page loads its script and uses the annotation actions;
  - multi-page, zoom, touch, and keyboard controls exist and the script uses
    `fitScale * zoom`;
  - attachment links carry assignment and problem scope.
- `node --check` on `worksheet.js`: passed.

## 5. Unverified / limits

- **No real browser PDF.js run, touch device, pinch gesture, or physical
  keyboard test was performed.** The tests are static/unit checks plus synthetic
  backend data.
- PDF rendering falls back to the existing local path; a malformed/encrypted PDF
  is not specifically handled here.
- No OCR, handwriting recognition, export, or external upload by design.
- No production data, real account, package install, commit, push, or deploy.
