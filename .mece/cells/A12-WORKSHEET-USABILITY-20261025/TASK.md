# A12-WORKSHEET-USABILITY-20261025

## Scope
Add page navigation, zoom, touch and keyboard operation to the existing local
worksheet annotation workspace, keeping normalized coordinates and local-only
PDF handling.

## Owned files
- `학생용_프로그램/worksheet.html`
- `학생용_프로그램/worksheet.js`
- `학생용_프로그램/worksheet.css`
- `tests/test_worksheet_ui.js` (new)

## Rules
- No OCR, handwriting recognition, external upload, conflict editing, or export.
- Annotations remain normalized (0..1) and are re-rendered on the correct page
  after paging and zooming.
- Touch and keyboard both work; existing student/teacher visibility and server
  permission checks are unchanged.
- PDFs never leave the browser.
- Test with synthetic multi-page PDF/image data; browser verification is separate.
