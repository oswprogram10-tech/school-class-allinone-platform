// Static integration checks for stage 5-6 UI wiring. These do not replace a
// real browser run; they catch missing action names, assets, and unsafe HTML.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), 'utf8');
const student = (...parts) => read('학생용_프로그램', ...parts);
const teacher = (...parts) => read('교사용_프로그램', ...parts);

test('A11 student video page loads its script and uses the per-prompt actions', () => {
  const html = student('video-activity.html');
  const script = student('video-activity.js');
  assert.match(html, /video-activity\.js/);
  assert.match(html, /영상 시청 시간은 이해도 평가에 사용하지 않습니다/);
  assert.match(script, /video-activities/);
  assert.match(script, /video-activity-detail/);
  assert.match(script, /video-response-save/);
  assert.match(script, /prompt_version/);
  assert.match(script, /video_position_seconds/);
  assert.match(script, /error\.status === 409/);
  assert.match(script, /parsed\.hash = 't='/);
  assert.doesNotMatch(script, /innerHTML/);
  assert.doesNotMatch(html, /<script[^>]+src="https?:/i);
});

test('A11 teacher view lists responses and does not infer watch time', () => {
  const script = student('essay-extra.js');
  assert.match(script, /async function videoActivityView/);
  assert.match(script, /video-activity-save/);
  assert.match(script, /video-activity-detail/);
  assert.match(script, /rights_confirmed/);
  assert.match(script, /학생이 적은 위치/);
  assert.match(script, /시청 시간은 이해도로 판정하지 않습니다/);
});

test('A12 worksheet page renders PDFs locally and uses the annotation actions', () => {
  const html = student('worksheet.html');
  const script = student('worksheet.js');
  assert.match(html, /worksheet\.js/);
  assert.match(html, /교사만 보기/);
  assert.match(html, /학생에게 공개/);
  assert.match(script, /worksheet-annotations/);
  assert.match(script, /worksheet-annotation-save/);
  assert.match(script, /worksheet-annotation-delete/);
  assert.match(script, /\/vendor\/pdfjs\/pdf\.mjs/);
  assert.match(script, /teacher_feedback/);
  assert.match(script, /author_role === 'teacher'/);
  assert.match(script, /선생님이 남긴 주석은 읽기만 할 수 있습니다/);
  assert.doesNotMatch(script, /innerHTML/);
  assert.doesNotMatch(script, /cdn\.|unpkg|jsdelivr/i);
});

test('A12 worksheet supports multi-page, zoom, touch, and keyboard without server rendering', () => {
  const html = student('worksheet.html');
  const script = student('worksheet.js');
  // Multi-page navigation controls and per-page rendering.
  assert.match(html, /id="prev"/);
  assert.match(html, /id="next"/);
  assert.match(script, /function goPage/);
  assert.match(script, /pdf\.numPages/);
  // Zoom controls and sane bounds.
  assert.match(html, /id="zoom-out"/);
  assert.match(html, /id="zoom-in"/);
  assert.match(html, /id="zoom-reset"/);
  assert.match(script, /function clampZoom/);
  assert.match(script, /Math\.min\(3, Math\.max\(0\.5/);
  assert.match(script, /fitScale \* zoom/);
  // Pointer events cover mouse, touch, and pen; pinch finalizes via setZoom.
  assert.match(script, /addEventListener\('pointerdown'/);
  assert.match(script, /addEventListener\('pointermove'/);
  assert.match(script, /addEventListener\('pointerup'/);
  assert.match(script, /addEventListener\('pointercancel'/);
  assert.match(script, /event\.pointerType === 'mouse'/);
  assert.match(script, /pointers\.size === 2/);
  assert.match(script, /pinch\.preview/);
  assert.match(script, /setZoom\(finalZoom\)/);
  assert.match(script, /setPointerCapture/);
  // Keyboard paging and zoom, ignored while typing.
  assert.match(script, /key === 'ArrowLeft'/);
  assert.match(script, /key === 'ArrowRight'/);
  assert.match(script, /key === 'PageUp'/);
  assert.match(script, /key === 'PageDown'/);
  assert.match(script, /key === '0'/);
  assert.match(script, /tag === 'INPUT'/);
  // Coordinates stay normalized (0..1) and markers use percentages.
  assert.match(script, /function overlayPoint/);
  assert.match(script, /getBoundingClientRect\(\)/);
  assert.match(script, /Number\(item\.x\) \* 100/);
  assert.match(script, /Number\(item\.width\) \* 100/);
  // PDFs stay local: no OCR, handwriting recognition, or external upload.
  assert.match(html, /OCR·손글씨 인식·외부 업로드를 하지 않습니다/);
  assert.doesNotMatch(script, /fetch\(['"]https?:/i);
  assert.doesNotMatch(script, /tesseract|handwriting|ocr|upload/i);
});

test('A12 attachment links carry assignment and problem scope', () => {
  const extra = student('essay-extra.js');
  assert.match(extra, /function renderAttachments\(parent,attachments,assignmentId,problemId\)/);
  assert.match(extra, /\/학생용_프로그램\/worksheet\.html\?/);
  assert.match(extra, /attachment-annotation-link/);
  const essay = student('essay.js');
  assert.match(essay, /renderAttachments\(answerPane,report\.problem\.attachments\|\|\[\],report\.assignment\.id,report\.problem\.id\)/);
  // studentAnswer(parent, id, options) (the student's answer screen) lives in essay-student-answer.js, loaded after essay.js (plan 5-3).
  const studentAnswerScreen = student('essay-student-answer.js');
  assert.match(studentAnswerScreen, /renderAttachments\(box,detail\.problem\.attachments\|\|\[\],id,detail\.problem\.id\)/);
});

test('A17 UI exposes edit, owner-only sharing, history, restore, and 409 guidance', () => {
  const script = student('essay-stage2.js');
  assert.match(script, /async function lessonTemplateEditPanel/);
  assert.match(script, /async function lessonTemplateCollabPanel/);
  assert.match(script, /lesson-template-save/);
  assert.match(script, /expected_revision/);
  assert.match(script, /lesson-template-share/);
  assert.match(script, /teacher_logins/);
  assert.match(script, /lesson-template-revisions/);
  assert.match(script, /lesson-template-restore/);
  assert.match(script, /error\.status === 409/);
  assert.match(script, /공동 편집자는 공유 권한을 바꿀 수 없습니다/);
  assert.match(script, /되돌리기 자체도 새 버전으로 기록됩니다/);
});

test('teacher navigation reaches video activities, worksheet flow, and paper cards', () => {
  const essay = student('essay.js');
  assert.match(essay, /view:'videos'/);
  assert.match(essay, /videos:typeof videoActivityView==='function'\?videoActivityView:recordsView/);
  assert.match(essay, /videos:\['수업','영상 질문 활동'\]/);
  assert.match(essay, /paper-card-scan\.html/);
  assert.match(essay, /video-activity\.html/);
  assert.match(teacher('paper-card-scan.html'), /paper-card-scan-core\.js/);
});
