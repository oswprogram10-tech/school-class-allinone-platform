// A13 paper-card scan: pure parsing helpers plus static guarantees for the
// server-backed teacher flow. No DOM, camera, QR library, or network is required
// here; browser/camera/printer behavior is reported separately as unverified.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const programDir = path.join(root, '교사용_프로그램');
const core = require(path.join(programDir, 'paper-card-scan-core.js'));
const script = fs.readFileSync(path.join(programDir, 'paper-card-scan.js'), 'utf8');
const html = fs.readFileSync(path.join(programDir, 'paper-card-scan.html'), 'utf8');

test('v2 student cards carry only an opaque server token', () => {
  const token = 'T'.repeat(24);
  const payload = core.makeTokenPayload(token);
  assert.deepEqual(payload, { v: 2, kind: 'student', t: token });
  assert.equal('student' in payload, false);
  assert.equal('student_id' in payload, false);
  const parsed = core.parsePayload(core.encodePayload(payload));
  assert.equal(parsed.ok, true);
  assert.equal(parsed.value.kind, 'student');
  assert.equal(parsed.value.token, token);
  assert.equal(JSON.stringify(payload).includes('student_name'), false);
});

test('answer cards keep the v1 class-wide payload and round-trip', () => {
  const answer = core.makeAnswerPayload(' B ');
  assert.deepEqual(answer, { v: 1, kind: 'answer', answer: 'B' });
  assert.deepEqual(core.parsePayload(core.encodePayload(answer)).value, answer);
});

test('legacy v1 student name cards still parse but never expose a token', () => {
  const legacy = core.makeStudentPayload(' S07 ');
  assert.deepEqual(legacy, { v: 1, kind: 'student', student: 'S07' });
  const parsed = core.parsePayload(core.encodePayload(legacy));
  assert.equal(parsed.ok, true);
  assert.equal(parsed.value.token, undefined);
  assert.equal(parsed.value.student, 'S07');
});

test('invalid or foreign QR payloads are rejected instead of guessed', () => {
  const cases = [
    '',
    'not json',
    '[]',
    'null',
    '{}',
    JSON.stringify({ v: 3, kind: 'student', t: 'T'.repeat(24) }),
    JSON.stringify({ v: 2, kind: 'answer', t: 'T'.repeat(24) }),
    JSON.stringify({ v: 2, kind: 'student', t: '' }),
    JSON.stringify({ v: 2, kind: 'student', t: 'short' }),
    JSON.stringify({ v: 1, kind: 'score', student: 'S01' }),
    JSON.stringify({ v: 1, kind: 'student', student: '' }),
    JSON.stringify({ v: 1, kind: 'student', student: 'x'.repeat(41) }),
    JSON.stringify({ v: 1, kind: 'answer', answer: '' }),
    JSON.stringify({ v: 1, kind: 'answer', answer: 42 })
  ];
  cases.forEach(value => assert.equal(core.parsePayload(value).ok, false, value));
});

test('card set generation stays bounded and uses only synthetic labels', () => {
  const cards = core.makeCardSet(3, 'M');
  assert.deepEqual(cards.map(card => card.label), ['M01', 'M02', 'M03']);
  assert.equal(core.makeCardSet(999, '').length, 60);
  assert.equal(core.makeCardSet(0, 'S').length, 1);
});

test('tally counts confirmed answers once and flags repeated student-answer pairs', () => {
  const summary = core.tally([
    { student: 'S01', answer: 'A' },
    { student: 'S01', answer: 'A' },
    { student: 'S01', answer: 'B' },
    { student: 'S02', answer: 'B' },
    { student: '', answer: 'C' }
  ]);
  assert.equal(summary.total, 4);
  assert.deepEqual(summary.counts, { A: 1, B: 2 });
  assert.deepEqual(summary.students.map(row => row.student), ['S01', 'S02']);
  assert.deepEqual(summary.students[0].answers, ['A', 'B']);
  assert.equal(summary.students[0].duplicates, 1);
});

test('teacher selects a class and activity, then asks the server to mint cards', () => {
  assert.match(html, /id="scan-class"/);
  assert.match(html, /id="scan-activity"/);
  assert.match(html, /id="activity-name"/);
  assert.match(html, /id="create-session"/);
  assert.match(script, /\/api\/essay\/classes/);
  assert.match(script, /\/api\/essay\/assignments/);
  assert.match(script, /\/api\/essay\/paper-card-session-create/);
  // Class and activity are read from the teacher's own selections, never free
  // text typed into a hidden field or a URL query.
  assert.match(script, /class_id: classId/);
  assert.match(script, /assignment_id: \$\('scan-activity'\)\.value \|\| null/);
  // The UI never constructs its own student tokens.
  assert.doesNotMatch(script, /makeStudentPayload/);
});

test('scans resolve server-side and stay unconfirmed until the teacher confirms', () => {
  assert.match(script, /\/api\/essay\/paper-card-resolve/);
  assert.match(script, /\/api\/essay\/paper-card-confirm/);
  assert.match(script, /idempotency_key/);
  assert.match(script, /state\.pending\.push/);
  // Pending scans live only in sessionStorage; confirmed results come back from
  // the server and are never merged into a local-only tally.
  assert.match(script, /sessionStorage\.setItem\(STORAGE_KEY/);
  assert.match(script, /sessionStorage\.getItem\(STORAGE_KEY/);
  assert.doesNotMatch(script, /localStorage|indexedDB/i);
  assert.match(script, /function confirmRecord/);
  assert.match(script, /function rejectRecord/);
  assert.match(script, /교사 확인을 기다리고 있습니다/);
  assert.doesNotMatch(script, /state\.confirmed\.push/);
});

test('duplicate, other-class, used, and misread cards surface explicit warnings', () => {
  ['PAPER_CARD_OTHER_CLASS', 'PAPER_CARD_TOKEN_USED', 'PAPER_CARD_TOKEN_UNKNOWN']
    .forEach(code => assert.match(script, new RegExp(code)));
  assert.match(script, /다른 학급·수업의 카드입니다/);
  assert.match(script, /이미 사용한 학생 카드입니다/);
  assert.match(script, /알 수 없는 카드입니다/);
  assert.match(script, /중복 가능/);
  assert.match(script, /잘못 읽은 카드/);
  assert.match(script, /다른 학급 카드/);
});

test('camera and image scanning use the browser detector or load the bundled QR reader on demand', () => {
  // Browser feature first; polyfill only when it is missing.
  assert.match(script, /if \(typeof BarcodeDetector === 'function'\) return Promise\.resolve\(BarcodeDetector\)/);
  assert.equal((script.match(/createElement\('script'\)/g) || []).length, 1, 'one script tag is created, in one place');
  assert.match(script, /vendor\/barcode-detector\/polyfill\.js/);
  assert.match(script, /detectorPromise = \(async/, 'the load is shared, so the script is added once');
  // wasm must come from the same origin, set before any detector exists.
  const prepare = script.indexOf('prepareZXingModule(');
  assert.ok(prepare > 0);
  assert.match(script, /vendor\/barcode-detector\/zxing_reader\.wasm/);
  assert.match(script, /new URL\(WASM_URL, location\.href\)/);
  assert.ok(prepare < script.indexOf('new Ctor('), 'prepareZXingModule runs before the first detector is created');
  assert.doesNotMatch(script, /jsdelivr|https?:\/\//i);
  // Both scan paths go through the shared loader; nothing preloads on boot.
  assert.equal((script.match(/await getDetector\(\)/g) || []).length, 2);
  assert.doesNotMatch(script.slice(script.indexOf('async function boot()')), /ensureQrDetector|getDetector/);
  // Failure keeps the manual input path and says so in plain words.
  assert.match(script, /QR 인식 준비 중…/);
  assert.match(script, /이 기기에서 QR 인식을 준비하지 못했습니다\. 카드 번호를 직접 입력해 주세요\./);
  assert.match(script, /getUserMedia/);
  assert.match(script, /getTracks\(\)\.forEach\(track => track\.stop\(\)\)/);
  assert.doesNotMatch(script, /'start-camera'\)\.disabled = !supported/);
  assert.doesNotMatch(script, /'card-image'\)\.disabled = !supported/);
  assert.match(script, /카메라 또는 이미지 파일로 카드 QR을 읽을 수 있습니다\. 읽지 못하면 카드 번호를 직접 입력해 주세요\./);
  assert.match(html, /id="manual-input"/);
  assert.match(html, /id="manual-read"/);
  assert.match(html, /\{"v":2,"kind":"student"/);
});

test('screen text uses no developer terms', () => {
  const visible = [...script.matchAll(/setStatus\([^;]*?'([^']*)'/g)].map(match => match[1]).join('\n');
  assert.doesNotMatch(visible, /BarcodeDetector|polyfill|wasm/i);
  assert.doesNotMatch(html, /BarcodeDetector/);
});

test('the page stays local: no OCR, handwriting, or external upload', () => {
  assert.match(html, /정확도를 보장하지 않습니다/);
  assert.match(html, /OCR·손글씨 인식이나 외부 업로드를 사용하지 않습니다/);
  assert.match(html, /paper-card-scan-core\.js/);
  assert.match(html, /paper-card-scan\.js/);
  assert.match(html, /qrcode\.min\.js/);
  assert.doesNotMatch(script, /innerHTML/);
  assert.doesNotMatch(script, /XMLHttpRequest|sendBeacon|new FormData|new WebSocket/);
  assert.doesNotMatch(script, /https?:\/\//);
  assert.doesNotMatch(html, /<script[^>]+src="https?:/i);
  // The only fetch calls are same-origin relative /api/essay endpoints.
  const paths = [...script.matchAll(/fetch\(([^,)]+)/g)].map(match => match[1].trim());
  paths.forEach(value => assert.match(value, /^(path|['"`]\/api\/essay\/)/, value));
});

test('the HTML ids used by the rewritten script all exist', () => {
  const ids = [...script.matchAll(/\$\('([a-z0-9-]+)'\)/g)].map(match => match[1]);
  assert.ok(ids.length > 10);
  [...new Set(ids)].forEach(id => assert.match(html, new RegExp(`id="${id}"`), id));
  ['student-count', 'student-prefix', 'generate-cards', 'reset-all']
    .forEach(id => assert.doesNotMatch(html, new RegExp(`id="${id}"`), id));
});

test('A13 teacher checklist gates export and never claims hardware validation', () => {
  // The checklist exists and names what the app cannot verify.
  const checklist = ['check-physical', 'check-duplicates', 'check-no-hardware', 'check-not-official'];
  checklist.forEach(id => assert.match(html, new RegExp(`id="${id}"`), id));
  assert.match(html, /카메라·프린터·QR 인쇄 상태와 인식 정확도를 검증할 수 없습니다/);
  assert.match(html, /정상 동작을 보증하지 않는다/);
  assert.match(html, /공식 성적·출결로 바로 옮기지 않고/);
  assert.match(html, /<input type="checkbox"/);
  assert.match(html, /input\[type="checkbox"\]/);

  // Every checklist box is required; a missing box fails closed.
  assert.match(script, /const CHECKLIST_IDS = \['check-physical', 'check-duplicates', 'check-no-hardware', 'check-not-official'\]/);
  assert.match(script, /CHECKLIST_IDS\.every\(id => \{/);
  assert.match(script, /return !!\(box && box\.checked\);/);

  // Export is disabled until the results exist and all four boxes are checked,
  // and the click handler re-checks instead of trusting the disabled state.
  assert.match(script, /\$\('export-csv'\)\.disabled = !\(complete && responses\.length > 0\);/);
  assert.match(script, /if \(!checklistComplete\(\)\) \{/);
  assert.match(script, /교사 확인 체크리스트 4개 항목을 먼저 확인해 주세요\./);
  assert.match(script, /CHECKLIST_IDS\.forEach\(id => \{/);
  assert.match(script, /box\.addEventListener\('change', syncChecklist\)/);
  assert.match(script, /syncChecklist\(\);/);

  // No hard-coded hardware success claim anywhere.
  assert.doesNotMatch(html, /카메라가 정상|프린터가 정상|QR이 정상/);
  assert.doesNotMatch(script, /카메라가 정상|프린터가 정상|QR이 정상/);
});

