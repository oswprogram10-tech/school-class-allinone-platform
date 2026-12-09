// One entry per photo slot in the wiki. Each entry:
//   id      photo id used in the mdx   role   which run group (ONLY=...)
//   device  'laptop' (1280x800) or 'phone' (390x844)
//   account which login is reused inside a browser context
//   run     async (h) => {...} gets the page ready; the capture script masks codes and takes the picture
//   skip    reason string when the photo cannot be taken (no run)
// Keep `id: '...'` on one line: the unit test reads this file as text.
import * as f from './flows.mjs';

const MAINT = 'http://127.0.0.1:5201';
const sa = (fn) => async (h) => { await f.schoolAdminLogin(h, h.shot.base || h.BASE); await fn(h); };
const saNode = (node, fn = async () => {}) => sa(async (h) => { await f.schoolAdminNode(h, node); await fn(h); });

// teacher: log in once per browser context, open "group > item", scroll to a heading, optional extra steps.
const tLogin = async (h) => {
  if (!h.context.__teacherReady) { await f.teacherLogin(h, h.shot.teacher || 'main'); h.context.__teacherReady = true; }
  else { await h.page.goto(h.BASE + '/teacher'); await h.page.locator('button.nav-trigger').first().waitFor({ state: 'visible', timeout: 30000 }); await h.page.waitForTimeout(6000); }
};
const T = (id, device, path, opt = {}) => ({
  id, role: 'teacher', device, account: opt.teacher || 'main-t', teacher: opt.teacher,
  run: async (h) => {
    await tLogin(h);
    if (path) await f.teacherMenu(h, path[0], path[1]);
    if (opt.cls) await f.saySelectClass(h, opt.cls);
    if (opt.pre) await opt.pre(h);
    if (opt.scroll) await f.scrollTo(h, opt.scroll, opt.offset);
    if (opt.post) await opt.post(h);
  },
});
const openSummary = async (h, text) => { await h.page.locator('summary', { hasText: text }).first().click(); await h.page.waitForTimeout(800); };

// student / guardian / public helpers
const stu = (h, i = 0) => h.fx.students.main[i];
const S = (id, device, opt) => ({
  id, role: 'student', device, account: 'stu' + (opt.who || 0), extraPatterns: opt.extraPatterns,
  run: async (h) => { await opt.run(h, stu(h, opt.who || 0)); },
});
const G = (id, device, tab, fn = async () => {}, key = 'two') => ({
  id, role: 'guardian', device, account: 'g-' + key,
  run: async (h) => { await f.guardianTab(h, h.fx.guardians[key], tab); await fn(h); },
});
const P = (id, device, run, extra = {}) => ({ id, role: 'public', device, account: 'pub-' + id, run, ...extra });
const openAssignment = async (h, title) => {
  const card = h.page.locator('section[data-assignment-id]').filter({ hasText: title }).first();
  await card.getByRole('button', { name: '문제·답안·피드백 보기' }).click();
  await h.page.waitForTimeout(2000);
};

export const shots = [
  // ================= teacher =================
  T('teacher-teacher-home-01', 'laptop', null),
  T('teacher-teacher-home-02', 'phone', null),
  T('teacher-today-01', 'laptop', null, { scroll: '과제 진행' }),
  T('teacher-today-02', 'phone', null, { scroll: '과제 진행' }),
  T('teacher-calendar-01', 'laptop', ['수업', '시간표·달력'], { scroll: '주간 시간표' }),
  T('teacher-calendar-02', 'phone', ['수업', '시간표·달력']),
  T('teacher-class-focus-01', 'laptop', ['수업', '수업 집중 모드'], { scroll: '집중 활동 설정 및 시작' }),
  T('teacher-lessons-index-01', 'laptop', ['수업', '시간표·달력'], { pre: async (h) => { await f.openMenuOnly(h, '수업'); } }),
  T('teacher-assignments-index-01', 'laptop', ['과제·평가', '과제']),
  T('teacher-assignment-create-01', 'laptop', ['과제·평가', '과제'], { pre: async (h) => openSummary(h, '새 과제 배포'), scroll: '새 과제 배포' }),
  T('teacher-assignment-create-02', 'phone', ['과제·평가', '과제'], { pre: async (h) => openSummary(h, '새 과제 배포'), scroll: '새 과제 배포' }),
  T('teacher-notices-01', 'laptop', ['과제·평가', '알림장'], { scroll: '새 알림장 작성' }),
  T('teacher-remedial-01', 'laptop', ['과제·평가', '과제'], { scroll: '맞춤 보충 과제 배정' }),
  T('teacher-thinking-spoon-01', 'laptop', ['과제·평가', '과제'], { scroll: '게임 연계 성찰 과제 배포' }),
  T('teacher-ai-tutor-01', 'laptop', ['과제·평가', 'AI 약속'], { scroll: '학생 동의 현황' }),
  T('teacher-curriculum-01', 'laptop', ['수업 자료', '교육과정 자료']),
  T('teacher-question-bank-01', 'laptop', ['수업 자료', '문제은행']),
  T('teacher-external-links-01', 'laptop', ['수업 자료', '외부 링크']),
  T('teacher-course-design-01', 'laptop', ['수업 자료', '수업 설계']),
  T('teacher-roster-01', 'laptop', ['우리 반', '학생 명단'], { scroll: '학생 목록' }),
  T('teacher-seating-01', 'laptop', ['우리 반', '자리 배치'], { scroll: '좌석표' }),
  T('teacher-guardians-02', 'laptop', ['우리 반', '보호자 연결'], { scroll: '주간 요약 공유' }),
  T('teacher-attendance-01', 'laptop', ['우리 반', '출결 참고'], { scroll: '학생별 출결' }),
  T('teacher-wellbeing-01', 'laptop', ['우리 반', '마음 체크인'], { scroll: '학생별 최근 기록' }),
  T('teacher-shop-01', 'laptop', ['우리 반', '우리 반 상점']),
  T('teacher-shop-02', 'laptop', ['우리 반', '우리 반 상점'], { scroll: '포인트 적립' }),
  T('teacher-showcase-01', 'laptop', ['우리 반', '학급 작품 전시실']),
  T('teacher-analytics-01', 'laptop', ['기록·분석', '학습 분석']),
  T('teacher-analytics-02', 'laptop', ['기록·분석', '학습 분석'], { scroll: '성취기준별 평가 증거' }),
  T('teacher-growth-01', 'laptop', ['기록·분석', '성장 기록'], { scroll: '학생 성장 포트폴리오' }),
  T('teacher-growth-02', 'laptop', ['기록·분석', '성장 기록'], { scroll: '학생별 성장 근거 통합 타임라인' }),
  T('teacher-account-01', 'phone', ['설정', '계정·데이터'], { scroll: '계정·보안' }),
  T('teacher-data-01', 'laptop', ['설정', '계정·데이터'], { scroll: '자료 내보내기' }),
  T('teacher-data-02', 'laptop', ['설정', '계정·데이터'], { scroll: '내 온라인 백업 설정' }),
  T('teacher-display-01', 'phone', ['설정', '화면 맞춤']),
  T('about-accessibility-01', 'laptop', ['설정', '화면 맞춤']),
  T('about-privacy-01', 'laptop', ['설정', '계정·데이터'], { scroll: '기록·백업' }),
  T('about-privacy-02', 'laptop', ['설정', '계정·데이터'], { scroll: '학교 개인정보 안내' }),
  T('teacher-glossary-01', 'laptop', ['우리 반', '학생 명단'], { pre: async (h) => { await f.openMenuOnly(h, '우리 반'); } }),

  // ================= school admin =================
  { id: 'school-admin-overview-01', role: 'school-admin', device: 'laptop', run: sa(async () => {}) },
  { id: 'school-admin-dashboard-01', role: 'school-admin', device: 'laptop', run: saNode('stats') },
  { id: 'school-admin-classes-01', role: 'school-admin', device: 'laptop', run: saNode('classes') },
  { id: 'school-admin-teacher-requests-01', role: 'school-admin', device: 'laptop', run: saNode('todo:requests') },
  { id: 'school-admin-teacher-requests-02', role: 'school-admin', device: 'laptop', run: saNode('todo:requests', async (h) => {
      await h.page.locator('button[aria-label$="가입 반려"]').first().click();
      const input = h.page.locator('[id^=reject-reason-]').first();
      await input.fill('학교 이름이 신청 정보와 달라 확인이 필요합니다.');
      await input.scrollIntoViewIfNeeded();
    }) },
  { id: 'school-admin-teacher-requests-03', role: 'school-admin', device: 'phone', run: saNode('todo:requests', async (h) => {
      await h.page.getByRole('button', { name: /^승인됨/ }).click();
      await h.page.waitForTimeout(1200);
      await h.page.locator('[data-request] button[aria-label$="승인 취소"]').first().click();
      await h.page.locator('#app-dialog').waitFor({ state: 'visible', timeout: 8000 });
    }) },
  { id: 'school-admin-teachers-01', role: 'school-admin', device: 'laptop', run: saNode('teachers') },
  { id: 'about-maintenance-01', role: 'school-admin', device: 'laptop', base: MAINT, account: 'maint', run: sa(async () => {}) },

  // ================= student =================
  S('student-index-01', 'laptop', { run: (h, st) => f.studentHome(h, st) }),
  S('student-home-01', 'laptop', { run: (h, st) => f.studentHome(h, st) }),
  S('student-home-02', 'phone', { run: async (h, st) => { await f.studentHome(h, st); await h.page.locator('[title^="내 메뉴"]').first().click(); await h.page.waitForTimeout(1200); } }),
  S('student-more-01', 'laptop', { run: async (h, st) => { await f.studentHome(h, st); await h.page.getByText('더 많은 활동').first().click(); await h.page.waitForTimeout(1500); await h.page.getByText('더 많은 활동').first().evaluate((el) => el.scrollIntoView({ block: 'start' })); await h.page.waitForTimeout(800); } }),
  S('student-more-02', 'phone', { run: (h, st) => f.studentTile(h, st, '설정') }),
  S('student-more-03', 'laptop', { run: async (h, st) => { await f.studentTile(h, st, '설정'); await h.page.getByText('화면 맞춤·접근성 설정').first().click(); await h.page.waitForTimeout(1500); } }),
  S('student-assignments-01', 'laptop', { run: (h, st) => f.studentTile(h, st, '과제 목록') }),
  S('student-assignments-02', 'phone', { who: 5, run: async (h, st) => { await f.studentTile(h, st, '과제 목록'); await openAssignment(h, '관찰한 내용 서술하기'); await f.scrollTo(h, '힌트'); } }),
  S('student-assignments-03', 'laptop', { who: 0, run: async (h, st) => { await f.studentTile(h, st, '과제 목록'); await openAssignment(h, '서술형 · 증발과 끓음'); } }),
  S('student-help-request-01', 'phone', { who: 5, run: async (h, st) => { await f.studentTile(h, st, '과제 목록'); await openAssignment(h, '관찰한 내용 서술하기'); await f.scrollTo(h, '도움 요청'); } }),
  S('student-todo-02', 'laptop', { run: (h, st) => f.studentTile(h, st, '내 할 일·알림장') }),
  S('student-schedule-01', 'laptop', { run: (h, st) => f.studentTile(h, st, '주간 일정') }),
  S('student-portfolio-01', 'laptop', { run: async (h, st) => { await f.studentTile(h, st, '내 성장 포트폴리오'); await h.page.getByRole('button', { name: '성장 기록 조회' }).click(); await h.page.waitForTimeout(2000); } }),
  S('student-inquiry-01', 'phone', { run: (h, st) => f.studentTile(h, st, '함께 탐구실') }),
  S('student-offline-01', 'phone', { who: 5, run: async (h, st) => { await f.studentTile(h, st, '과제 목록'); await openAssignment(h, '관찰한 내용 서술하기'); await h.context.setOffline(true); await h.page.waitForTimeout(2500); h.page.once('close', () => h.context.setOffline(false)); } }),
  P('student-login-01', 'phone', async (h) => { await h.page.goto(h.BASE + '/student'); await h.page.waitForTimeout(2500); }),
  P('student-login-03', 'phone', async (h) => { await h.page.goto(h.BASE + '/student'); await h.page.getByText('그림 비밀번호로 로그인').first().click(); await h.page.waitForTimeout(2000); }),
  P('student-faq-01', 'phone', async (h) => {
    await h.page.goto(h.BASE + '/student');
    await h.page.locator('#login-form input[name=login]').fill('예시-ID');
    await h.page.locator('#login-form input[name=password]').fill('000000');
    await h.page.locator('#login-form').getByRole('button', { name: '로그인', exact: true }).click();
    await h.page.waitForTimeout(2500);
    await h.page.locator('#login-form input[name=login]').fill('');
    await h.page.locator('#login-form input[name=password]').fill('');
  }),

  // ================= guardian =================
  G('guardian-index-01', 'phone', 'home'),
  G('guardian-home-01', 'phone', 'home', async (h) => { await h.page.getByRole('button', { name: /모두 보기|바꾸기/ }).first().click(); await h.page.waitForTimeout(1200); }),
  G('guardian-home-02', 'laptop', 'home'),
  G('guardian-records-01', 'laptop', 'records'),
  G('guardian-records-02', 'phone', 'records', async (h) => { await f.scrollTo(h, '출결', 40); }),
  G('guardian-records-03', 'phone', 'records', async (h) => { await f.scrollTo(h, '선생님께 알리기', 40); }),
  G('guardian-messages-01', 'phone', 'messages'),
  G('guardian-messages-02', 'laptop', 'messages', async (h) => { await h.page.getByText('류서진').first().click().catch(() => {}); await h.page.waitForTimeout(1500); }),
  G('guardian-letters-01', 'phone', 'notices'),
  G('guardian-letters-02', 'laptop', 'notices', async (h) => { await h.page.getByText('현장 체험학습 참가 동의').first().click(); await h.page.waitForTimeout(1500); }),
  G('guardian-settings-01', 'laptop', 'me'),
  G('guardian-signup-01', 'phone', 'home'),
  G('about-accessibility-03', 'phone', 'me'),

  // ================= public / school =================
  P('school-apply-01', 'laptop', async (h) => { await h.page.goto(h.BASE + '/school/apply/'); await h.page.waitForTimeout(1500); }),
  P('school-apply-02', 'phone', async (h) => { await h.page.goto(h.BASE + '/school/apply/'); await h.page.waitForTimeout(1500); }),
  P('school-admin-setup-01', 'laptop', async (h) => { await h.page.goto(h.BASE + '/school/'); await h.page.waitForTimeout(2000); }),
  { id: 'school-admin-setup-02', role: 'school-admin', device: 'laptop', run: saNode('todo:requests') },
  P('start-overview-01', 'laptop', async (h) => { await h.page.goto(h.BASE + '/wiki/start/'); await h.page.waitForTimeout(2000); }),
  P('about-overview-01', 'phone', async (h) => { await h.page.goto(h.BASE + '/wiki/about/'); await h.page.waitForTimeout(2000); }),
  P('about-browsers-01', 'phone', async (h) => { await h.page.goto(h.BASE + '/'); await h.page.waitForTimeout(2500); }),
  P('teacher-signup-01', 'laptop', async (h) => {
    await h.page.goto(h.BASE + '/teacher');
    await h.page.getByText('학교 코드로 가입 신청').first().click();
    await h.page.locator('input[name=invite_code]').fill('SGI1.demo0001.' + 'a'.repeat(40));
    await h.page.getByRole('button', { name: '학교 확인' }).click();
    await h.page.waitForTimeout(2500);
    await f.scrollTo(h, '학교 코드로 가입 신청', 40);
  }),
  P('teacher-signup-02', 'laptop', async (h) => {
    const rows = await f.registryRequests(); const r = rows.find((x) => x.request_id === 'req-demo-0004');
    await h.page.goto(h.BASE + '/teacher');
    await h.page.getByText('가입 신청 확인').first().click().catch(() => {});
    await h.page.locator('input[name=request_id]').fill(r.request_id);
    await h.page.locator('input[name=applicant_key]').fill(r.applicant_key);
    await h.page.getByRole('button', { name: '상태 확인' }).click();
    await h.page.waitForTimeout(2500);
    await f.scrollTo(h, '가입 신청 확인', 40);
  }),
  P('teacher-signup-03', 'phone', async (h) => {
    const rows = await f.registryRequests(); const r = rows.find((x) => x.request_id === 'req-demo-0004');
    await h.page.goto(h.BASE + '/teacher');
    await h.page.getByText('가입 신청 확인').first().click().catch(() => {});
    await h.page.locator('input[name=request_id]').fill(r.request_id);
    await h.page.locator('input[name=applicant_key]').fill(r.applicant_key);
    await h.page.getByRole('button', { name: '상태 확인' }).click();
    await h.page.waitForTimeout(2500);
    await f.scrollTo(h, '승인 완료 · 계정 만들기', 40);
  }),
];
