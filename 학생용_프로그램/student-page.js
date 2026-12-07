/* 학생이 따로 여는 페이지(함께 탐구실·영상 질문 활동·학급 게임 참여·예전 학급 화면,
   그리고 시작 판에서 연 알림 설정·앱 목록)에 시작 판과 같은 색 띠와 '뒤로' 단추를 붙인다.
   - 학생용_프로그램의 학생 페이지에서는 항상, 함께 쓰는 페이지(/notifications.html, /apps.html)에서는
     주소에 ?from=student가 있을 때만 동작한다. 교사·보호자 화면은 그대로 둔다.
   - 띠 색은 학생이 누른 타일 색(sessionStorage, essay.js의 studentTone)이고, 없으면 페이지 기본색. */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;
  const START = '/학생용_프로그램/essay.html';
  const TONE_KEY = 'thinkgrow-student-tone';
  const path = (() => { try { return decodeURIComponent(location.pathname); } catch (e) { return location.pathname; } })();
  const fromStudent = /(?:^|[?&])from=student(?:&|$)/.test(location.search);
  const PAGES = [
    {test: /\/학생용_프로그램\/inquiry\.html$/, title: '함께 탐구실', tone: 't7', head: 'body > header', tools: ['#identity', '#logout']},
    {test: /\/학생용_프로그램\/video-activity\.html$/, title: '영상 질문 활동', tone: 't4', head: 'body > header', tools: ['#identity']},
    {test: /\/학생용_프로그램\/game-entry\.html$/, title: '학급 게임 참여', tone: 't5', head: 'body > header', tools: []},
    {test: /\/학생용_프로그램\/(?:index\.html)?$/, title: '기존 학급·게임 화면', tone: 't9', head: '', tools: [], legacy: true},
    {test: /^\/notifications\.html$/, title: '알림 설정', tone: 't9', head: '.topbar', tools: ['#theme-toggle'], shared: true},
    {test: /^\/apps\.html$/, title: '앱 목록', tone: 't9', head: 'body > header.app-header', tools: ['#theme-toggle'], shared: true}
  ];
  const page = PAGES.find(item => item.test.test(path));
  if (!page || (page.shared && !fromStudent)) return;

  function ensureStyle() {
    if (document.querySelector('link[href$="student-tile.css"]')) return;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = '/학생용_프로그램/student-tile.css';
    document.head.append(link);
  }
  function savedTone() {
    try { return sessionStorage.getItem(TONE_KEY) || ''; } catch (e) { return ''; }
  }
  function backIcon() {
    if (typeof window.studentIcon === 'function') return window.studentIcon('chevron-left');
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '2.4');
    svg.setAttribute('stroke-linecap', 'square');
    const path = document.createElementNS(ns, 'path');
    path.setAttribute('d', 'M15 5l-7 7 7 7');
    svg.append(path);
    return svg;
  }
  function build() {
    const body = document.body;
    if (!body || body.querySelector('.student-page-band')) return;
    ensureStyle();
    body.classList.add('student-tile', 'student-page');
    if (page.legacy) body.classList.add('student-legacy');
    body.dataset.studentTone = /^[tx][1-9]$/.test(savedTone()) ? savedTone() : page.tone;
    if (!body.dataset.role) body.dataset.role = 'student';

    const band = document.createElement('div');
    band.className = 'student-page-band';
    const inner = document.createElement('div');
    inner.className = 'student-page-band-inner';
    const back = document.createElement('a');
    back.className = 'student-page-back';
    back.href = START;
    back.setAttribute('aria-label', '시작 화면으로 돌아가기');
    back.append(backIcon());
    const crumb = document.createElement('span');
    crumb.className = 'student-page-crumb';
    crumb.textContent = '시작';
    const tools = document.createElement('div');
    tools.className = 'student-page-tools';
    page.tools.forEach(selector => {
      const node = document.querySelector(selector);
      if (node) tools.append(node);
    });
    const title = document.createElement('h1');
    title.className = 'student-page-title';
    title.textContent = page.title;
    inner.append(back, crumb, tools, title);
    band.append(inner);

    const head = page.head ? document.querySelector(page.head) : null;
    if (head) {
      head.classList.add('student-page-hidden-head');
      // 원래 머리줄의 제목(h1)은 띠의 제목과 겹치므로 화면 읽기에서도 빼 둔다.
      head.setAttribute('aria-hidden', 'true');
      head.querySelectorAll('a, button, input, select').forEach(node => node.setAttribute('tabindex', '-1'));
    }
    // 띠는 페이지 맨 위(건너뛰기 링크 다음)에 둔다.
    const skip = body.querySelector(':scope > .skip-link');
    if (skip) skip.after(band); else body.prepend(band);
    // 예전 화면은 참여 코드 창이 화면 전체를 덮으므로 띠 높이만큼 내려 '뒤로' 단추가 보이게 한다.
    if (page.legacy) {
      const measure = () => body.style.setProperty('--legacy-band', band.offsetHeight + 'px');
      measure();
      window.addEventListener('resize', measure);
    }
    // 함께 쓰는 페이지 안의 '홈으로'·'교사 화면으로' 같은 링크가 학생을 다른 곳으로 보내지 않게 한다.
    if (page.shared) {
      document.querySelectorAll('a[href="/"], a[href="/교사용_프로그램/essay.html"]').forEach(link => {
        if (!band.contains(link)) link.href = START;
      });
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build, {once: true});
  else build();
}());
