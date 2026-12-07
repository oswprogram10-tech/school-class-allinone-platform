// Generates 학생용_프로그램/student-icons.js from lucide-static icon-nodes.json (only the icons the student screens use).
// Usage (from the repository root):
//   npm pack lucide-static   (in a scratch folder, then extract the tarball)
//   node scripts/build_student_icons.js <extracted>/package
// It does not add a dependency to the project; only the listed icons are copied, with the license notice.
const fs = require('fs');
const path = require('path');
const pkg = process.argv[2];
const nodes = require(path.resolve(pkg, 'icon-nodes.json'));
const version = require(path.resolve(pkg, 'package.json')).version;
const license = fs.readFileSync(path.resolve(pkg, 'LICENSE'), 'utf8');
const featherList = (license.match(/derived from the Feather project:\s*\n\s*\n([^\n]+)/) || [])[1].split(/,\s*/);

// icon -> motion, or [motion, accent child indexes]
const SPEC = {
  'chevron-left': 'nudge-l', 'arrow-left': 'nudge-l', 'chevron-right': 'nudge-r', 'arrow-right': 'nudge-r', 'play': 'nudge-r', 'log-in': 'nudge-r',
  'chevron-down': 'nudge-d', 'upload': 'nudge-u', 'save': 'press',
  'external-link': 'fly', 'send': 'fly', 'rocket': 'fly',
  'clipboard-check': ['draw-accent', [2]], 'circle-check': ['draw-accent', [1]], 'shield-check': ['draw-accent', [1]],
  'check': 'draw', 'x': 'draw', 'circle': 'draw', 'square': 'draw', 'stairs-arrow-up-right': 'draw', 'type': 'draw',
  'pencil': 'wiggle', 'notebook-pen': 'wiggle', 'calendar': 'wiggle', 'message-circle': 'wiggle', 'gamepad-2': 'wiggle', 'map': 'wiggle',
  'ticket': 'wiggle', 'mic': 'wiggle', 'speech': 'wiggle', 'door-open': 'wiggle', 'file-text': 'wiggle', 'clipboard-list': 'wiggle',
  'hand': 'wiggle', 'circle-question-mark': 'wiggle', 'ruler': 'wiggle', 'flag': 'wiggle',
  'video': 'pop', 'image': 'pop', 'book-open': 'pop', 'folder': 'pop', 'folder-open': 'pop', 'circle-stop': 'pop', 'pause': 'pop',
  'users': 'pop', 'monitor': 'pop', 'camera': 'pop', 'clapperboard': 'pop',
  'sprout': 'grow', 'chart-column': 'grow',
  'bell': 'ring', 'lock': ['lift-accent', [1]], 'trash': ['lift-accent', [3, 4]],
  'house': 'bounce', 'armchair': 'bounce', 'thumbs-up': 'bounce', 'headphones': 'bounce', 'pin': 'bounce',
  'layout-grid': 'turn', 'plus': 'turn', 'settings': 'spin', 'refresh-cw': 'spin', 'rotate-cw': 'spin', 'hourglass': 'flip',
  'heart': 'beat', 'star': 'twist', 'sparkles': 'twist', 'puzzle': 'twist', 'link': 'twist', 'undo-2': 'twist',
  'target': 'pulse', 'lightbulb': 'pulse', 'volume-2': 'pulse',
  'search': 'orbit', 'eye': 'blink', 'eye-off': 'blink',
  'triangle-exclamation-point': 'shake', 'handshake': 'shake', 'eraser': 'shake', 'siren': 'shake', 'arrow-left-right': 'shake', 'megaphone': 'shake'
};
const missing = Object.keys(SPEC).filter(name => !nodes[name]);
if (missing.length) { console.error('missing icons:', missing.join(' ')); process.exit(1); }

const icons = {};
const motions = {};
const accents = {};
for (const [name, spec] of Object.entries(SPEC)) {
  icons[name] = nodes[name].map(([tag, attrs]) => [tag, attrs]);
  if (Array.isArray(spec)) { motions[name] = spec[0]; accents[name] = spec[1]; } else motions[name] = spec;
}
const feather = Object.keys(SPEC).filter(name => featherList.includes(name));

const out = `/* 학생 화면 단추 아이콘과 움직임.
   - 그림: Lucide 아이콘 ${version} (https://lucide.dev, ISC 라이선스) 중 학생 화면에 쓰는 ${Object.keys(icons).length}개만 옮겨 담음.
     그중 ${feather.join(', ')}는 Feather(MIT 라이선스, Copyright (c) 2013-present Cole Bemis)에서 온 그림입니다.
     전체 고지문: 학생용_프로그램/vendor/lucide-LICENSE.txt
   - 움직임: 참고 영상 분석(docs/design/icon-motion-reference-2026-12-07.md)을 바탕으로 직접 만든 CSS(student-tile.css).
     단추에 마우스를 올렸을 때와 누를 때만 한 번 움직인다. 기기의 '동작 줄이기'를 켜면 움직이지 않는다.
   - 학생 페이지(body.student-tile)에서만 단추 글자 앞의 그림 문자(💡, 🎯, ← 등)를 선 아이콘으로 바꾼다.
   이 파일은 scripts/build_student_icons.js로 만든다. 직접 고치지 말고 그 스크립트를 고쳐 다시 만든다. */
(function () {
  'use strict';
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  const NS = 'http://www.w3.org/2000/svg';
  const ICONS = ${JSON.stringify(icons)};
  const MOTION = ${JSON.stringify(motions)};
  const ACCENT = ${JSON.stringify(accents)};
  // 시작 판 타일 아이콘 이름(essay.js METRO_ICONS) -> Lucide 이름
  const ALIAS = {task: 'clipboard-check', cal: 'calendar', book: 'book-open', chat: 'message-circle', search: 'search', video: 'video',
    game: 'gamepad-2', sprout: 'sprout', bell: 'bell', lock: 'lock', text: 'type', shield: 'shield-check', home: 'house',
    apps: 'layout-grid', back: 'chevron-left', gear: 'settings', heart: 'heart', seat: 'armchair', star: 'star', image: 'image',
    target: 'target', stairs: 'stairs-arrow-up-right', map: 'map'};
  // 단추 글자 앞의 그림 문자 -> Lucide 이름
  const EMOJI = {'⚠': 'triangle-exclamation-point', '✅': 'circle-check', '💡': 'lightbulb', '❌': 'x', '⭕': 'circle', '→': 'arrow-right',
    '←': 'arrow-left', '◀': 'chevron-left', '▶': 'play', '↗': 'external-link', '↩': 'undo-2', '↔': 'arrow-left-right', '🎯': 'target',
    '📝': 'notebook-pen', '💾': 'save', '📋': 'clipboard-list', '🌱': 'sprout', '🖥': 'monitor', '💬': 'message-circle', '⭐': 'star',
    '🌟': 'sparkles', '✨': 'sparkles', '📄': 'file-text', '✓': 'check', '✔': 'check', '🎮': 'gamepad-2', '⏳': 'hourglass', '🏁': 'flag',
    '✕': 'x', '✖': 'x', '🗑': 'trash', '⏹': 'circle-stop', '🔍': 'search', '🔎': 'search', '🤝': 'handshake', '👍': 'thumbs-up',
    '🧩': 'puzzle', '📁': 'folder', '📂': 'folder-open', '📊': 'chart-column', '✏': 'pencil', '✍': 'pencil', '🧹': 'eraser', '📏': 'ruler',
    '⬜': 'square', '⚪': 'circle', '🎧': 'headphones', '🔊': 'volume-2', '🚨': 'siren', '🚀': 'rocket', '⏸': 'pause', '🎫': 'ticket',
    '🔒': 'lock', '📌': 'pin', '📤': 'upload', '🗣': 'speech', '👥': 'users', '🚪': 'door-open', '🎤': 'mic', '📷': 'camera',
    '🔄': 'refresh-cw', '↻': 'rotate-cw', '🔔': 'bell', '📅': 'calendar', '🗓': 'calendar', '🏠': 'house', '⚙': 'settings',
    '❓': 'circle-question-mark', '📚': 'book-open', '📖': 'book-open', '🎬': 'clapperboard', '🔗': 'link', '➕': 'plus', '🙋': 'hand',
    '📢': 'megaphone', '🖼': 'image', '❤': 'heart', '📨': 'send', '📮': 'send'};
  // 그림 문자만 있던 단추에 붙일 이름(글자가 없어질 때만 씀)
  const NAME = {x: '닫기', check: '확인', 'arrow-right': '다음', 'arrow-left': '이전', 'chevron-left': '이전', play: '재생', pause: '일시 정지',
    trash: '지우기', 'file-text': '문서 보기', 'external-link': '새 창으로 열기', 'refresh-cw': '새로 고침', 'rotate-cw': '다시 하기'};
  const HOST = 'button, summary, a[href], [role="button"], [role="tab"]';
  const LEAD = /^\\s*(\\p{Extended_Pictographic}|[←→↑↓↻✓✔✕✖▶◀↗↩↔⬜⚪])\\uFE0F?\\s*/u;
  const TAIL = /\\s*(→)\\uFE0F?\\s*$/u;

  function studentIcon(name, className) {
    const key = ICONS[name] ? name : (ALIAS[name] || 'layout-grid');
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '2');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('class', 'sicon' + (className ? ' ' + className : ''));
    svg.dataset.icon = key;
    svg.dataset.motion = MOTION[key] || 'pop';
    const accent = ACCENT[key] || [];
    ICONS[key].forEach(([tag, attrs], index) => {
      const node = document.createElementNS(NS, tag);
      Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
      node.setAttribute('pathLength', '1');
      if (accent.includes(index)) node.setAttribute('class', 'sicon-accent');
      svg.append(node);
    });
    return svg;
  }
  window.studentIcon = studentIcon;
  window.studentIconKey = name => (ICONS[name] ? name : ALIAS[name] || null);

  // 누를 때(손가락·마우스·Enter/Space) 한 번 움직이게 한다. 마우스를 올렸을 때는 CSS :hover가 맡는다.
  function play(host) {
    if (!host || !host.querySelector || !host.querySelector('.sicon')) return;
    host.classList.remove('sicon-play');
    host.classList.add('sicon-reset');
    void host.getBoundingClientRect();
    host.classList.remove('sicon-reset');
    host.classList.add('sicon-play');
    clearTimeout(host.__siconTimer);
    host.__siconTimer = setTimeout(() => host.classList.remove('sicon-play'), 1100);
  }
  document.addEventListener('pointerdown', event => {
    const target = event.target;
    if (target && target.closest) play(target.closest(HOST));
  }, true);
  document.addEventListener('keydown', event => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    const target = event.target;
    if (target && target.closest) play(target.closest(HOST));
  }, true);

  // 학생 페이지에서만: 단추 글자 앞(또는 끝 →)의 그림 문자를 선 아이콘으로 바꾼다.
  const studentPage = () => !!document.body && document.body.classList.contains('student-tile');
  function textNodes(host) {
    const list = [];
    const walker = document.createTreeWalker(host, NodeFilter.SHOW_TEXT, {
      acceptNode: node => (node.parentNode && node.parentNode.closest && node.parentNode.closest('svg')) || !node.nodeValue.trim()
        ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT
    });
    while (walker.nextNode()) list.push(walker.currentNode);
    return list;
  }
  function decorateHost(host) {
    const texts = textNodes(host);
    if (!texts.length) return;
    const first = texts[0];
    const lead = first.nodeValue.match(LEAD);
    if (lead) {
      const icon = EMOJI[lead[1]];
      if (icon) {
        const rest = first.nodeValue.slice(lead[0].length);
        const others = texts.slice(1).some(node => node.nodeValue.trim());
        const named = rest.trim() || others || host.getAttribute('aria-label') || host.getAttribute('title');
        if (!named && NAME[icon]) host.setAttribute('aria-label', NAME[icon]);
        if (named || NAME[icon]) {
          first.nodeValue = rest;
          first.parentNode.insertBefore(studentIcon(icon, 'sicon-inline'), first);
        }
      }
    }
    const last = texts[texts.length - 1];
    const tail = last.nodeValue.match(TAIL);
    if (tail && last.nodeValue.trim().length > 1) {
      last.nodeValue = last.nodeValue.slice(0, tail.index);
      last.parentNode.insertBefore(studentIcon(EMOJI[tail[1]], 'sicon-inline sicon-after'), last.nextSibling);
    }
  }
  function decorateExtras() {
    const cue = document.querySelector('.launch-more-cue');
    if (cue && !cue.querySelector('.sicon')) cue.append(studentIcon('chevron-down', 'sicon-inline sicon-after'));
    const shut = document.querySelector('.launch-menu-close');
    if (shut && !shut.querySelector('.sicon')) shut.prepend(studentIcon('x', 'sicon-inline'));
  }
  let queued = false;
  function decorate() {
    queued = false;
    if (!studentPage()) return;
    document.querySelectorAll(HOST).forEach(decorateHost);
    decorateExtras();
  }
  function schedule() {
    if (queued) return;
    queued = true;
    (window.requestAnimationFrame || setTimeout)(decorate);
  }
  function start() {
    schedule();
    if (typeof MutationObserver === 'function') {
      new MutationObserver(schedule).observe(document.body, {childList: true, subtree: true, characterData: true});
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
  else start();
}());
`;
fs.writeFileSync('학생용_프로그램/student-icons.js', out);
fs.mkdirSync('학생용_프로그램/vendor', {recursive: true});
fs.writeFileSync('학생용_프로그램/vendor/lucide-LICENSE.txt',
  `Lucide icons (lucide-static ${version}) used by 학생용_프로그램/student-icons.js\nSource: https://github.com/lucide-icons/lucide\n\n` + license);
console.log('icons', Object.keys(icons).length, 'feather', feather.length, 'bytes', out.length);
