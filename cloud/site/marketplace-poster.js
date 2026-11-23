'use strict';
/* Marketplace auto poster (MKCOVER): draws a paper-like poster on a 2D canvas for a material
   that has no cover picture. Pure helpers (ratio, layoutTitle, ...) are also exported for Node
   tests. Colors come from the marketplace CSS custom properties (--mk-kind-*, --mk-paper*) and
   the shared --tg-* tokens; nothing here invents a color of its own. */
(function (root) {
  const KIND_LABEL = { problem: '문항', game: '게임', class_material: '수업 자료', game_content: '게임 자료' };
  const KIND_VAR = { problem: '--mk-kind-problem', game: '--mk-kind-game',
    class_material: '--mk-kind-material', game_content: '--mk-kind-content' };
  // Width : height. A title over 18 characters gets one step taller inside the same kind.
  const BASE_RATIO = { problem: [3, 4], game: [4, 5], class_material: [2, 3], game_content: [1, 1] };
  const LONGER_RATIO = { '3:4': [2, 3], '4:5': [3, 4], '2:3': [2, 3], '1:1': [4, 5] };
  const LONG_TITLE_CHARS = 18;
  const BUILTIN_LABEL = '생각쑥쑥 기본 제공';
  const SHARED_LABEL = '선생님 공유';

  function kindOf(row) { return row && KIND_LABEL[row.type] ? row.type : 'problem'; }
  function charCount(text) { return Array.from(String(text == null ? '' : text)).length; }

  /* Ratio of the picture a row shows: the cover's own ratio first, else the kind's poster ratio. */
  function ratio(row) {
    const cover = row && row.cover;
    if (cover && Number(cover.w) > 0 && Number(cover.h) > 0) return { w: Number(cover.w), h: Number(cover.h) };
    const base = BASE_RATIO[kindOf(row)];
    const pair = charCount(row && row.title) > LONG_TITLE_CHARS ? LONGER_RATIO[base.join(':')] : base;
    return { w: pair[0], h: pair[1] };
  }
  function heightFor(row, width) { const r = ratio(row); return Math.round(width * r.h / r.w); }

  function sourceLabel(row) {
    if (row && typeof row.source_label === 'string' && row.source_label) return row.source_label;
    return row && (row.runtime === 'builtin' || row.source_type === 'builtin') ? BUILTIN_LABEL : SHARED_LABEL;
  }
  function metaLine(row) {
    const parts = [row && row.subject, row && row.grade_band].filter(Boolean);
    return parts.length ? parts.join(' · ') : KIND_LABEL[kindOf(row)];
  }

  /* Rough width of a character in "em" units: hangul and CJK are full width. */
  function unitWidth(ch) {
    const code = ch.codePointAt(0);
    if (code === 0x20 || code === 0x3000) return 0.35;
    if (code <= 0x7f) {
      if (ch >= 'A' && ch <= 'Z') return 0.68;
      if ((ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9')) return 0.56;
      return 0.4;
    }
    return 1;
  }
  function measure(chars) { let sum = 0; for (const ch of chars) sum += unitWidth(ch); return sum; }

  /* Break a title into at most maxLines lines of at most maxUnits width. Prefers spaces, breaks
     inside a word only when the word is longer than a line, and ends the last line with an
     ellipsis when text is left over. */
  function layoutTitle(title, maxUnits, maxLines) {
    maxUnits = Math.max(Number(maxUnits) || 0, 1);
    maxLines = Math.max(Math.floor(Number(maxLines) || 1), 1);
    const text = String(title == null ? '' : title).replace(/\s+/g, ' ').trim() || '(제목 없음)';
    const chars = Array.from(text);
    const lines = [];
    let i = 0;
    while (i < chars.length && lines.length < maxLines) {
      while (i < chars.length && chars[i] === ' ') i += 1;
      if (i >= chars.length) break;
      let width = 0, j = i, lastSpace = -1;
      while (j < chars.length) {
        const w = unitWidth(chars[j]);
        if (width + w > maxUnits && j > i) break;
        width += w;
        if (chars[j] === ' ') lastSpace = j;
        j += 1;
      }
      let end = j;
      if (j < chars.length && chars[j] !== ' ' && lastSpace > i) end = lastSpace;
      lines.push(chars.slice(i, end).join('').trimEnd());
      i = end;
    }
    while (i < chars.length && chars[i] === ' ') i += 1;
    if (i < chars.length) {
      const last = Array.from(lines[lines.length - 1]);
      while (last.length && measure(last) + unitWidth('…') > maxUnits) last.pop();
      lines[lines.length - 1] = last.join('').trimEnd() + '…';
    }
    return lines;
  }

  function hashString(text) {
    let h = 2166136261;
    for (let i = 0; i < text.length; i += 1) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  function seeded(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  const exported = { ratio, heightFor, layoutTitle, unitWidth, sourceLabel, metaLine, kindOf,
    KIND_LABEL, LONG_TITLE_CHARS, hashString, seeded };
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
  if (typeof document === 'undefined') return;

  /* ------------------------------------------------------------------ browser part */
  function currentTheme() { return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light'; }

  /* Read the tokens for a theme. The other theme is read by switching the attribute for the
     length of one synchronous read; nothing is painted in between. */
  function readTokens(theme, kind) {
    const el = document.documentElement;
    const previous = el.getAttribute('data-theme');
    const want = theme === 'dark' ? 'dark' : 'light';
    const swap = want !== currentTheme();
    if (swap) el.setAttribute('data-theme', want);
    try {
      const style = getComputedStyle(el);
      const read = name => style.getPropertyValue(name).trim();
      return {
        kind: read(KIND_VAR[kind]) || read('--tg-accent') || 'CanvasText',
        paper: read('--mk-paper') || read('--tg-surface-2') || 'Canvas',
        grain: read('--mk-paper-grain') || read('--tg-line') || 'GrayText',
        ink: read('--tg-text') || 'CanvasText',
        muted: read('--tg-text-muted') || 'GrayText',
        font: getComputedStyle(document.body).fontFamily || 'sans-serif',
      };
    } finally {
      if (swap) {
        if (previous === null) el.removeAttribute('data-theme'); else el.setAttribute('data-theme', previous);
      }
    }
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  const PATTERNS = {
    problem(ctx, W, H, color) {            // ruled notebook lines and a margin line
      ctx.strokeStyle = color; ctx.lineWidth = Math.max(1, W * 0.004);
      ctx.globalAlpha = 0.3;
      for (let y = H * 0.2; y < H; y += H * 0.062) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
      ctx.globalAlpha = 0.55; ctx.lineWidth = Math.max(1.5, W * 0.006);
      ctx.beginPath(); ctx.moveTo(W * 0.15, 0); ctx.lineTo(W * 0.15, H); ctx.stroke();
    },
    game(ctx, W, H, color) {               // dot grid
      ctx.fillStyle = color; ctx.globalAlpha = 0.36;
      const step = W * 0.07;
      for (let y = step; y < H; y += step) for (let x = step; x < W; x += step) {
        ctx.beginPath(); ctx.arc(x, y, Math.max(1.2, W * 0.0065), 0, Math.PI * 2); ctx.fill();
      }
    },
    class_material(ctx, W, H, color) {     // two big circles
      ctx.fillStyle = color;
      ctx.globalAlpha = 0.16; ctx.beginPath(); ctx.arc(W * 0.84, H * 0.2, W * 0.46, 0, Math.PI * 2); ctx.fill();
      ctx.globalAlpha = 0.26; ctx.beginPath(); ctx.arc(W * 0.1, H * 0.86, W * 0.34, 0, Math.PI * 2); ctx.fill();
    },
    game_content(ctx, W, H, color) {       // diagonal stripes
      ctx.strokeStyle = color; ctx.lineWidth = Math.max(2, W * 0.014); ctx.globalAlpha = 0.24;
      for (let k = -H; k < W; k += W * 0.1) { ctx.beginPath(); ctx.moveTo(k, H); ctx.lineTo(k + H, 0); ctx.stroke(); }
    },
  };

  /* Draw the poster for a row. opts: width (css px of the picture, default 360), theme, ratio
     ({w,h}, default the kind's poster ratio; a cover on the row is ignored), dpr. */
  function draw(canvas, row, opts) {
    opts = opts || {};
    const kind = kindOf(row);
    const r = opts.ratio || ratio(Object.assign({}, row, { cover: null }));
    const W = Math.max(Math.round(opts.width || 360), 60);
    const H = Math.round(W * r.h / r.w);
    const dpr = opts.dpr || Math.min(root.devicePixelRatio || 1, 2);
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    const tokens = readTokens(opts.theme || currentTheme(), kind);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const rand = seeded(hashString(String(row && row.title || '') + '|' + kind));

    // Paper with a faint grain.
    ctx.globalAlpha = 1; ctx.fillStyle = tokens.paper; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = tokens.grain;
    for (let n = Math.round(W * H / 90); n > 0; n -= 1) {
      ctx.globalAlpha = 0.2 + rand() * 0.35;
      ctx.fillRect(rand() * W, rand() * H, rand() < 0.12 ? 1.6 : 0.9, rand() < 0.12 ? 1.6 : 0.9);
    }
    PATTERNS[kind](ctx, W, H, tokens.kind);
    ctx.globalAlpha = 1;

    const m = W * 0.08;
    // Kind tag.
    const tagSize = W * 0.056;
    ctx.font = '700 ' + tagSize + 'px ' + tokens.font;
    const tagText = KIND_LABEL[kind];
    const tagW = ctx.measureText(tagText).width + tagSize * 1.4, tagH = tagSize * 1.9;
    ctx.fillStyle = tokens.kind; roundRect(ctx, m, m, tagW, tagH, tagH / 2); ctx.fill();
    ctx.fillStyle = tokens.paper; ctx.textBaseline = 'middle'; ctx.textAlign = 'left';
    ctx.fillText(tagText, m + tagSize * 0.7, m + tagH / 2 + tagSize * 0.04);

    // Footer: subject and grade, then the source.
    const footSize = W * 0.05, srcSize = W * 0.042;
    const srcY = H - m - srcSize * 0.5;
    const metaY = srcY - srcSize * 1.5 - footSize * 0.5;
    const panelTop = m + tagH + W * 0.05;
    const panelBottom = metaY - footSize * 1.0;
    const panelH = Math.max(panelBottom - panelTop, W * 0.2);
    // A paper panel keeps the title readable over the pattern.
    ctx.globalAlpha = 0.9; ctx.fillStyle = tokens.paper;
    roundRect(ctx, m * 0.6, panelTop, W - m * 1.2, panelH, W * 0.03); ctx.fill();
    ctx.globalAlpha = 1;

    const innerW = W - m * 2;
    let size = W * 0.118, lines = [], fits = false;
    for (; size >= W * 0.066; size -= W * 0.004) {
      const maxLines = Math.max(Math.floor((panelH - size * 0.5) / (size * 1.3)), 1);
      lines = layoutTitle(row && row.title, innerW / size, Math.min(maxLines, 6));
      if (!/…$/.test(lines[lines.length - 1])) { fits = true; break; }
    }
    if (!fits) {
      size = W * 0.066;
      const maxLines = Math.max(Math.floor((panelH - size * 0.5) / (size * 1.3)), 1);
      lines = layoutTitle(row && row.title, innerW / size, Math.min(maxLines, 6));
    }
    ctx.font = '800 ' + size + 'px ' + tokens.font;
    ctx.fillStyle = tokens.ink; ctx.textBaseline = 'top'; ctx.textAlign = 'left';
    const blockH = lines.length * size * 1.3;
    let y = panelTop + Math.max((panelH - blockH) / 2, size * 0.2);
    for (const line of lines) { ctx.fillText(line, m, y); y += size * 1.3; }

    ctx.textBaseline = 'middle';
    ctx.font = '500 ' + footSize + 'px ' + tokens.font;
    ctx.fillStyle = tokens.muted;
    ctx.fillText(Array.from(metaLine(row)).length > 22 ? Array.from(metaLine(row)).slice(0, 21).join('') + '…' : metaLine(row), m, metaY);
    ctx.font = '700 ' + srcSize + 'px ' + tokens.font;
    ctx.fillStyle = tokens.kind;
    ctx.fillText(sourceLabel(row), m, srcY);

    // Frame in the kind color.
    ctx.strokeStyle = tokens.kind; ctx.lineWidth = Math.max(2, W * 0.012); ctx.globalAlpha = 1;
    ctx.strokeRect(ctx.lineWidth / 2, ctx.lineWidth / 2, W - ctx.lineWidth, H - ctx.lineWidth);
    return canvas;
  }

  async function fontsReady(fontFamily) {
    try {
      if (document.fonts && document.fonts.load) {
        await Promise.race([
          Promise.all([document.fonts.load('800 24px ' + fontFamily, '가나다'), document.fonts.load('500 24px ' + fontFamily, '가나다'),
            document.fonts.ready]),
          new Promise(resolve => setTimeout(resolve, 1500)),
        ]);
      }
    } catch { /* system fonts need no wait */ }
  }

  const thumbs = new Map();
  /* Promise of a blob URL for the poster of this row at this width. The same row, size and
     theme are drawn once. */
  function thumbUrl(row, size, opts) {
    opts = opts || {};
    const theme = opts.theme || currentTheme();
    const key = [kindOf(row), row && row.id, row && row.title, row && row.subject, row && row.grade_band,
      sourceLabel(row), size, theme].join('\u0001');
    if (thumbs.has(key)) return thumbs.get(key);
    const promise = (async () => {
      await fontsReady(getComputedStyle(document.body).fontFamily || 'sans-serif');
      const canvas = document.createElement('canvas');
      draw(canvas, row, { width: size, theme });
      const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
      if (!blob) throw new Error('poster not drawn');
      return URL.createObjectURL(blob);
    })();
    thumbs.set(key, promise);
    promise.catch(() => thumbs.delete(key));
    if (thumbs.size > 240) {
      const oldest = thumbs.keys().next().value;
      thumbs.get(oldest).then(url => URL.revokeObjectURL(url), () => {});
      thumbs.delete(oldest);
    }
    return promise;
  }

  root.MarketPoster = { ratio, heightFor, draw, thumbUrl, layoutTitle, fontsReady, kindLabel: KIND_LABEL };
})(typeof window !== 'undefined' ? window : globalThis);
