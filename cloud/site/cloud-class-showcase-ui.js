'use strict';
// B17 Classroom Showcase & Moderated Comments UI (E07, E09, E11, C05).
// Class-scoped exhibition, teacher-gated work selection, and moderated peer comments.
// SHOW: media attachments (image/audio/video/document), teacher-authored works and the archive.
// "1:23", or "1:02:03" from one hour up. Kept in its own scope (no top-level names in the shared script scope);
// shared through window.TGShowcaseFormat and, for the node test, module.exports.
(() => {
  const formatDuration = seconds => {
    const total = Math.max(0, Math.round(Number(seconds) || 0));
    const h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), s = total % 60;
    const two = n => String(n).padStart(2, '0');
    return h ? h + ':' + two(m) + ':' + two(s) : m + ':' + two(s);
  };
  if (typeof module === 'object' && module && module.exports) module.exports = {formatDuration};
  (typeof window === 'object' ? window : globalThis).TGShowcaseFormat = Object.freeze({formatDuration});
})();
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;
  const formatDuration = (typeof window === 'object' ? window : globalThis).TGShowcaseFormat.formatDuration;

  const style = document.createElement('style');
  style.textContent = `
    .showcase-page{display:grid;gap:18px}
    .showcase-page input,.showcase-page select,.showcase-page textarea{max-width:100%;box-sizing:border-box}
    .showcase-page .utility-help,.showcase-modal .utility-help{overflow-wrap:anywhere}
    .showcase-grid{display:grid;grid-template-columns:repeat(auto-fill, minmax(300px, 1fr));gap:16px;margin-top:14px}
    .showcase-item-card{padding:18px;border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);background:var(--tg-surface);color:var(--tg-text);display:grid;gap:10px;box-shadow:var(--tg-shadow);min-width:0;overflow-wrap:anywhere}
    .showcase-item-head{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
    .showcase-item-title{font-size:16px}
    .showcase-item-by{margin:0;font-weight:600}
    .showcase-item-meta{margin:0}
    .showcase-item-preview{font-size:14px;color:var(--tg-text);margin:4px 0;white-space:pre-wrap;line-height:1.6;overflow-wrap:anywhere}
    .showcase-item-note{font-size:12px;color:var(--tg-accent-text);background:var(--tg-accent-soft);padding:6px 10px;border-radius:6px;overflow-wrap:anywhere}
    .showcase-thumb{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:8px;background:var(--tg-surface-2)}
    .showcase-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;border:1px solid var(--tg-line)}
    .showcase-badge-published,.showcase-badge-approved{background:var(--tg-accent-soft);color:var(--tg-accent-text)}
    .showcase-badge-draft{background:var(--tg-surface-2);color:var(--tg-text-muted)}
    .showcase-badge-hidden{background:var(--tg-danger-soft);color:var(--tg-danger)}
    .showcase-badge-archived{background:var(--tg-surface-2);color:var(--tg-text-muted);border-style:dashed}
    .showcase-badge-pending{background:var(--tg-warning-soft);color:var(--tg-warning)}
    .showcase-comments-box{display:grid;gap:10px;margin-top:12px;padding:14px;background:var(--tg-surface-2);border-radius:var(--tg-radius-sm);border:1px solid var(--tg-line)}
    .showcase-comment-row{padding:10px 12px;border-radius:8px;background:var(--tg-surface);color:var(--tg-text);border:1px solid var(--tg-line);font-size:13px;line-height:1.5;overflow-wrap:anywhere}
    .showcase-comment-pending{background:var(--tg-warning-soft);border-color:var(--tg-warning)}
    .showcase-comment-head{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:4px}
    .showcase-comment-text{color:var(--tg-text);margin-bottom:6px}
    .showcase-comment-advice{font-size:11px;color:var(--tg-warning);margin-top:4px}
    .showcase-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}
    .showcase-actions-tight{margin-top:6px}
    .showcase-actions-flush{margin-top:0}
    .showcase-actions-end{justify-content:flex-end}
    .showcase-tabs{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
    .showcase-tab{min-height:38px;padding:8px 16px;border:1px solid var(--tg-line);border-radius:999px;background:var(--tg-surface);color:var(--tg-text);font:inherit;font-weight:650;cursor:pointer}
    .showcase-tab[aria-selected="true"]{background:var(--tg-accent-soft);border-color:var(--tg-accent);color:var(--tg-accent-text)}
    .showcase-modal{position:fixed;inset:0;background:color-mix(in srgb, var(--tg-text) 50%, transparent);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px;box-sizing:border-box}
    .showcase-modal-box{background:var(--tg-surface);color:var(--tg-text);border:1px solid var(--tg-line);border-radius:var(--tg-radius);padding:24px;width:100%;max-width:700px;max-height:90vh;overflow-y:auto;overflow-x:hidden;display:grid;grid-template-columns:minmax(0,1fr);gap:14px;box-sizing:border-box;align-content:start}
    .showcase-modal-box>*{min-width:0}.showcase-modal-box h2,.showcase-modal-box h3,.showcase-modal-box p{overflow-wrap:anywhere}
    .showcase-modal-box h3{margin-top:10px}
    .showcase-modal [hidden]{display:none !important}
    .showcase-modal label{display:grid;gap:6px;font-size:13px;font-weight:650;color:var(--tg-text);min-width:0}
    .showcase-modal input:not([type=radio]):not([type=checkbox]),.showcase-modal select,.showcase-modal textarea{width:100%;max-width:100%;min-height:38px;box-sizing:border-box;border:1px solid var(--tg-line);border-radius:8px;padding:8px 10px;font:inherit;background:var(--tg-surface);color:var(--tg-text)}
    .showcase-pane{display:grid;gap:14px}
    .showcase-stack{display:grid;gap:8px}
    .showcase-radio-row{display:flex;gap:8px 18px;flex-wrap:wrap}.showcase-modal .showcase-radio-row label{display:flex;align-items:center;gap:6px}
    .showcase-modal pre{white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%;box-sizing:border-box}
    .showcase-preview{white-space:pre-wrap;max-height:220px;overflow:auto}
    .showcase-detail-body{padding:14px;background:var(--tg-surface-2);border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);white-space:pre-wrap;line-height:1.7;overflow-wrap:anywhere}
    .showcase-detail-body.student{padding:16px;font-size:15px;line-height:1.75}
    .showcase-strong-small{font-size:13px}
    .showcase-wrap{overflow-wrap:anywhere}
    .showcase-check-row{display:flex;align-items:center;gap:10px;min-width:0}.showcase-check-row img{width:56px;height:42px;object-fit:cover;border-radius:6px;flex:none;background:var(--tg-surface-2)}
    .showcase-modal .showcase-check-row{display:flex;align-items:center;font-weight:500}
    .showcase-file-list{display:grid;gap:8px}.showcase-file-row{display:flex;align-items:center;gap:8px 12px;flex-wrap:wrap;padding:8px 10px;border:1px solid var(--tg-line);border-radius:8px;min-width:0}
    .showcase-file-row .showcase-file-name{flex:1 1 140px;min-width:0;overflow-wrap:anywhere;font-size:13px}
    .showcase-file-row .utility-help{margin:0}
    .showcase-file-row img{width:40px;height:30px;object-fit:cover;border-radius:4px;flex:none}
    .showcase-file-error{color:var(--tg-danger)}
    .showcase-media-list{display:grid;grid-template-columns:minmax(0,1fr);gap:12px}.showcase-media-item{display:grid;gap:6px;min-width:0}
    .showcase-media-item img,.showcase-media-item video{max-width:100%;height:auto;border-radius:8px;background:var(--tg-surface-2)}
    .showcase-media-item img{cursor:zoom-in}.showcase-media-item audio{width:100%;max-width:100%}
    .showcase-doc-frame{width:100%;height:70vh;border:1px solid var(--tg-line);border-radius:8px;background:var(--tg-surface);box-sizing:border-box}
    .showcase-slide{padding:12px;border:1px solid var(--tg-line);border-radius:8px;background:var(--tg-surface);overflow-wrap:anywhere}.showcase-slide h4{margin:0 0 8px}.showcase-slide img{max-width:100%;height:auto}
    .showcase-zoom{display:grid;gap:10px}.showcase-zoom img{max-width:100%;height:auto;border-radius:8px}
    .showcase-comment-input{display:grid;gap:8px;margin-top:8px}
    .showcase-comment-input textarea{width:100%;box-sizing:border-box}
    .showcase-comment-submit{display:flex;justify-content:flex-end}
    @media(max-width:760px){.showcase-grid{grid-template-columns:minmax(0,1fr)}}
    @media(max-width:480px){.showcase-modal-box{padding:16px}}
  `;
  document.head?.append(style);

  // EXHIBIT: three-step exhibition styles (wheel styles live in cloud-exhibition-wheel.js).
  const exhibitStyle = document.createElement('style');
  exhibitStyle.textContent = `
    .showcase-app,.showcase-crumbs,.showcase-stage,.showcase-art,.showcase-ex-row,.showcase-wall,.showcase-cell,.showcase-cell-inner,.showcase-viewer,.showcase-viewer-main,.showcase-viewer-label,.showcase-cover-pick,.showcase-cover-preview,.showcase-wall-head,.showcase-detail-body{box-sizing:border-box}
    .showcase-app{display:grid;gap:12px;min-width:0}
    .showcase-crumbs{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:13px;color:var(--tg-text-muted);min-width:0}
    .showcase-crumb{background:none;border:0;padding:4px 2px;font:inherit;color:var(--tg-accent-text);cursor:pointer;text-decoration:underline;overflow-wrap:anywhere;text-align:left}
    .showcase-crumb-here{color:var(--tg-text);text-decoration:none;font-weight:650;cursor:default}
    .showcase-stage{min-width:0;display:grid;gap:14px;align-content:start}
    .showcase-stage-in{animation:showcase-stage-in .35s var(--tg-ease,ease) both}
    .showcase-stage[data-reduced="true"].showcase-stage-in{animation-name:showcase-stage-fade}
    @keyframes showcase-stage-in{from{opacity:0;transform:scale(.97)}to{opacity:1;transform:none}}
    @keyframes showcase-stage-fade{from{opacity:0}to{opacity:1}}
    .showcase-wheel-host{min-width:0}
    .showcase-empty{padding:24px 4px}
    .showcase-ex-list{list-style:none;margin:0;padding:0;display:grid;gap:8px}
    .showcase-ex-row{display:flex;gap:8px 12px;align-items:center;flex-wrap:wrap;padding:12px 14px;border:.5px solid var(--tg-line-strong);border-radius:12px;background:var(--tg-surface);overflow-wrap:anywhere}
    .showcase-badge-ex-open{background:var(--tg-accent-soft);color:var(--tg-accent-text)}
    .showcase-badge-ex-draft{background:var(--tg-warning-soft);color:var(--tg-warning)}
    .showcase-badge-ex-closed{background:var(--tg-surface-2);color:var(--tg-text-muted)}
    .showcase-badge-ex-archived{background:var(--tg-surface-2);color:var(--tg-text-muted);border-style:dashed}
    .showcase-wall-head{display:grid;gap:8px;padding-bottom:6px;border-bottom:1px solid var(--tg-line);min-width:0}
    .showcase-wall-meta{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
    .showcase-wall-month{font-size:13px;font-weight:650;color:var(--tg-text-muted)}
    .showcase-wall-title,.showcase-viewer-title{margin:0;font-family:"Noto Serif KR","AppleMyungjo","Batang",serif;font-size:clamp(24px,5vw,34px);line-height:1.25;overflow-wrap:anywhere}
    .showcase-wall-sub,.showcase-wall-desc{margin:0;overflow-wrap:anywhere}
    .showcase-wall-desc{line-height:1.6;white-space:pre-wrap}
    .showcase-wall{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-auto-rows:8px;column-gap:12px;min-width:0}
    @media(min-width:600px){.showcase-wall{grid-template-columns:repeat(3,minmax(0,1fr))}}
    @media(min-width:900px){.showcase-wall{grid-template-columns:repeat(4,minmax(0,1fr))}}
    .showcase-cell{min-width:0;align-self:start}
    .showcase-cell-inner{display:grid;gap:6px;min-width:0}
    .showcase-art{position:relative;display:block;width:100%;padding:0;border:.5px solid var(--tg-line-strong);border-radius:6px;background:var(--tg-surface);color:var(--tg-text);font:inherit;cursor:pointer;overflow:hidden;text-align:left;box-shadow:0 1px 2px color-mix(in srgb,var(--tg-text) 8%,transparent)}
    .showcase-art:focus-visible{outline:2px solid var(--tg-focus);outline-offset:2px}
    .showcase-art.is-pending{aspect-ratio:4/3;background:var(--tg-surface-2)}
    .showcase-art img{display:block;width:100%;height:auto}
    .showcase-art-play{position:absolute;right:8px;bottom:8px;padding:2px 8px;border-radius:999px;background:color-mix(in srgb,var(--tg-text) 70%,transparent);color:var(--tg-surface);font-size:12px}
    .showcase-art-paper,.showcase-art-icon{display:grid;gap:6px;padding:14px;background:var(--tg-surface);overflow-wrap:anywhere}
    .showcase-art-paper strong,.showcase-art-icon strong{font-family:"Noto Serif KR","AppleMyungjo","Batang",serif;font-size:15px}
    .showcase-art-text{font-size:13px;line-height:1.5;color:var(--tg-text-muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
    .showcase-art-icon{background:var(--tg-surface-2);aspect-ratio:4/3;align-content:center;justify-items:start}
    .showcase-art-glyph{font-size:22px;font-weight:700;color:var(--tg-accent-text)}
    .showcase-cell-label{font-size:12px;color:var(--tg-text-muted);overflow-wrap:anywhere;padding:0 2px}
    .showcase-cell-actions{margin-top:0}
    .showcase-cell-actions .showcase-badge{align-self:center}
    .showcase-viewer{display:grid;grid-template-columns:minmax(0,1fr) minmax(220px,300px);gap:20px;align-items:start;min-width:0}
    .showcase-viewer-main{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;min-width:0}
    .showcase-viewer-main>*{min-width:0}
    .showcase-viewer-label{display:grid;gap:10px;min-width:0;overflow-wrap:anywhere;align-content:start}
    .showcase-viewer-nav{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
    .showcase-viewer-count{font-size:13px;color:var(--tg-text-muted)}
    .showcase-film .showcase-media-list{grid-template-columns:none;grid-auto-flow:column;grid-auto-columns:minmax(240px,86%);overflow-x:auto;padding-bottom:6px}
    .showcase-film .showcase-media-list:has(.showcase-media-item:only-child){grid-template-columns:minmax(0,1fr);grid-auto-flow:row;grid-auto-columns:auto;overflow-x:visible}
    .showcase-viewer-comments{min-width:0}
    .showcase-closed-note{margin:8px 0 0}
    .showcase-cover-picks{display:grid;grid-template-columns:repeat(auto-fill,minmax(88px,1fr));gap:8px}
    .showcase-cover-pick{padding:0;border:1px solid var(--tg-line);border-radius:8px;overflow:hidden;background:var(--tg-surface-2);cursor:pointer}
    .showcase-cover-pick img{display:block;width:100%;aspect-ratio:4/3;object-fit:cover}
    .showcase-cover-preview{max-width:100%;height:auto;border-radius:8px;border:.5px solid var(--tg-line-strong)}
    @media(max-width:600px){.showcase-viewer{grid-template-columns:minmax(0,1fr)}.showcase-viewer-main{order:0}.showcase-viewer-label{order:1}}
    .showcase-wall-head-cover{margin:0;max-width:none;grid-template-columns:minmax(0,1fr);justify-content:stretch;justify-items:start}
    .showcase-wall-head-cover .showcase-wall-cover{justify-self:stretch}
    .showcase-wall-cover{width:100%;height:clamp(120px,22vw,220px);border-radius:16px;overflow:hidden;background:var(--tg-surface-2)}
    .showcase-wall-cover img{display:block;width:100%;height:100%;object-fit:cover}
    .showcase-intro{position:fixed;inset:0;z-index:2000;overflow:hidden;cursor:pointer}
    .showcase-intro-half{position:absolute;top:0;bottom:0;width:50%;overflow:hidden;background:black;background:color-mix(in srgb,black 96%,transparent)}
    .showcase-intro-half[data-side="left"]{left:0}
    .showcase-intro-half[data-side="right"]{right:0}
    body.theme-high-contrast .showcase-intro-half{background:black}
    .showcase-intro-pillar{position:absolute;top:0;bottom:0;width:clamp(84px,16vw,200px)}
    .showcase-intro-half[data-side="left"] .showcase-intro-pillar{left:clamp(12px,5vw,72px)}
    .showcase-intro-half[data-side="right"] .showcase-intro-pillar{right:clamp(12px,5vw,72px)}
    .showcase-intro-tile{position:absolute;left:0;top:0;width:100%;aspect-ratio:4/3;border-radius:10px;overflow:hidden;background:color-mix(in srgb,white 8%,transparent);will-change:transform}
    .showcase-intro-tile img{display:block;width:100%;height:100%;object-fit:cover}
    .showcase-intro-title{position:absolute;left:0;right:0;top:50%;margin:0;padding:0 24px;transform:translateY(-50%);text-align:center;pointer-events:none;font-family:"Noto Serif KR","AppleMyungjo","Batang",serif;font-size:clamp(28px,5vw,64px);line-height:1.25;color:white;color:color-mix(in srgb,white 96%,transparent);overflow-wrap:anywhere}
    .showcase-intro-word{display:inline-block;margin:0 .14em}
    .showcase-intro-live{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
    .showcase-enter-zoom{position:fixed;z-index:1900;margin:0;display:grid;place-items:center;overflow:hidden;border-radius:16px;transform-origin:0 0;pointer-events:none;background:var(--tgx-bg,var(--tg-surface-2));color:var(--tgx-ink,var(--tg-text))}
    .showcase-enter-zoom img{position:absolute;inset:0;width:100%;height:100%;max-width:none;border-radius:0;object-fit:cover}
    .showcase-enter-initial{font-family:"Noto Serif KR","AppleMyungjo","Batang",serif;font-size:clamp(28px,6vw,56px);font-weight:700}
    /* SHOWVIEW: teacher's one-work view. List tabs on the left, one big frame on the right; a phone gets the frame, then a row. */
    .showcase-view2,.showcase-view2-list,.showcase-view2-row,.showcase-view2-frame,.showcase-view2-info,.showcase-view2-body{box-sizing:border-box}
    .showcase-view2{display:grid;grid-template-columns:minmax(220px,300px) minmax(0,1fr);grid-template-rows:auto auto auto;column-gap:0;row-gap:14px;align-items:start;min-width:0}
    .showcase-view2>*{min-width:0}
    .showcase-view2-list{grid-column:1;grid-row:1 / span 3;display:grid;gap:4px;align-content:start;padding:12px 0;max-height:var(--v2-frame-h,70vh);overflow-y:auto;overflow-x:hidden;overscroll-behavior:contain}
    .showcase-view2-frame{grid-column:2;grid-row:1;position:relative;width:100%;padding:12px;border-radius:16px;overflow:hidden;background:var(--tg-surface-2);touch-action:pan-y}
    .showcase-view2-stage{position:relative;width:100%;aspect-ratio:4/3;max-height:70vh;border-radius:8px;overflow:hidden}
    .showcase-view2-info{grid-column:2;grid-row:2;display:grid;gap:10px;padding-left:20px;overflow-wrap:anywhere;align-content:start}
    .showcase-view2-body{grid-column:2;grid-row:3;display:grid;gap:12px;padding-left:20px}
    .showcase-view2-body>*{min-width:0}
    .showcase-view2-layer{position:absolute;inset:0;display:grid;opacity:0;transition:opacity 320ms ease}
    .showcase-view2-layer.is-on{opacity:1}
    .showcase-view2-layer img{display:block;width:100%;height:100%;object-fit:contain}
    .showcase-view2-layer .showcase-art-paper,.showcase-view2-layer .showcase-art-icon{height:100%;aspect-ratio:auto;align-content:center;justify-items:start;padding:clamp(16px,4vw,40px)}
    .showcase-view2-layer .showcase-art-paper strong,.showcase-view2-layer .showcase-art-icon strong{font-size:clamp(18px,3vw,28px)}
    .showcase-view2-layer .showcase-art-text{font-size:15px;-webkit-line-clamp:6}
    .showcase-view2-row{position:relative;display:block;width:100%;padding:8px 14px 8px 10px;border:0;border-radius:12px 0 0 12px;background:transparent;color:var(--tg-text);font:inherit;text-align:left;cursor:pointer}
    body[data-role] .showcase-view2 button.showcase-view2-row[role="option"]{min-height:0;border-radius:12px 0 0 12px;box-shadow:none}
    .showcase-view2-row:focus-visible{outline:2px solid var(--tg-focus);outline-offset:-2px}
    .showcase-view2-head{display:flex;gap:8px;align-items:baseline;min-width:0}
    .showcase-view2-num{flex:none;font-size:12px;color:var(--tg-text-muted)}
    .showcase-view2-thumb{display:none}
    .showcase-view2-name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:650}
    .showcase-view2-tab{display:grid;grid-template-rows:0fr;transition:grid-template-rows 220ms ease}
    .showcase-view2-tab-in{display:grid;gap:2px;min-height:0;overflow:hidden;font-size:13px;line-height:1.5;color:var(--tg-text-muted)}
    .showcase-view2-tab-in strong{color:var(--tg-text);font-weight:600}
    .showcase-view2-tab-text{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
    .showcase-view2-row[aria-selected="true"]{background:var(--tg-surface-2)}
    .showcase-view2-row[aria-selected="true"] .showcase-view2-tab{grid-template-rows:1fr}
    .showcase-view2-row[aria-selected="true"]::before,.showcase-view2-row[aria-selected="true"]::after{content:"";position:absolute;right:0;width:12px;height:12px;pointer-events:none}
    .showcase-view2-row[aria-selected="true"]::before{top:-12px;background:radial-gradient(circle at 0 0,transparent 12px,var(--tg-surface-2) 12.5px)}
    .showcase-view2-row[aria-selected="true"]::after{bottom:-12px;background:radial-gradient(circle at 0 100%,transparent 12px,var(--tg-surface-2) 12.5px)}
    @media(hover:hover) and (min-width:701px){
      .showcase-view2-row:hover{background:var(--tg-surface-2)}
      .showcase-view2-row:hover .showcase-view2-tab{grid-template-rows:1fr}
      .showcase-view2-row:hover::before,.showcase-view2-row:hover::after{content:"";position:absolute;right:0;width:12px;height:12px;pointer-events:none}
      .showcase-view2-row:hover::before{top:-12px;background:radial-gradient(circle at 0 0,transparent 12px,var(--tg-surface-2) 12.5px)}
      .showcase-view2-row:hover::after{bottom:-12px;background:radial-gradient(circle at 0 100%,transparent 12px,var(--tg-surface-2) 12.5px)}
    }
    .showcase-view2-live{position:absolute;width:1px;height:1px;margin:0;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
    .showcase-stage[data-reduced="true"] .showcase-view2-layer,.showcase-stage[data-reduced="true"] .showcase-view2-tab{transition:none}
    @media(prefers-reduced-motion:reduce){.showcase-view2-layer,.showcase-view2-tab{transition:none}}
    body.theme-high-contrast .showcase-view2-row::before,body.theme-high-contrast .showcase-view2-row::after{display:none}
    body.theme-high-contrast .showcase-view2-row[aria-selected="true"]{outline:2px solid var(--tg-text);outline-offset:-2px}
    @media(max-width:700px){
      .showcase-view2{grid-template-columns:minmax(0,1fr)}
      .showcase-view2-frame{grid-column:1;grid-row:1;padding:0}
      .showcase-view2-stage{border-radius:0}
      .showcase-view2-list{grid-column:1;grid-row:2;display:flex;gap:8px;max-height:none;padding:4px;overflow-x:auto;overflow-y:hidden;scroll-snap-type:x mandatory}
      .showcase-view2-info{grid-column:1;grid-row:3;padding-left:0}
      .showcase-view2-body{grid-column:1;grid-row:4;padding-left:0}
      .showcase-view2-row{flex:0 0 80px;width:80px;padding:0;border:2px solid transparent;border-radius:10px;background:transparent;scroll-snap-align:center}
      body[data-role] .showcase-view2 button.showcase-view2-row[role="option"]{border-radius:10px}
      .showcase-view2-row[aria-selected="true"]{background:transparent;border-color:var(--tg-accent-text)}
      .showcase-view2-row[aria-selected="true"]::before,.showcase-view2-row[aria-selected="true"]::after{display:none}
      .showcase-view2-head{display:grid;justify-items:center;gap:4px;width:76px}
      .showcase-view2-num,.showcase-view2-tab{display:none}
      .showcase-view2-thumb{display:block;width:64px;height:64px;border-radius:8px;overflow:hidden;background:var(--tg-surface-2)}
      .showcase-view2-thumb img{display:block;width:100%;height:100%;object-fit:cover}
      .showcase-view2-name{width:76px;font-size:12px;text-align:center}
    }
  `;
  document.head?.append(exhibitStyle);

  const MB = 1024 * 1024;
  const MEDIA_LIMIT = 6;
  const FILE_KINDS = {png:'image', jpg:'image', jpeg:'image', webp:'image', mp3:'audio', m4a:'audio', wav:'audio',
    ogg:'audio', webm:'video', mp4:'video', pdf:'document', hwp:'document', hwpx:'document', pptx:'document'};
  const ACCEPT = '.png,.jpg,.jpeg,.webp,.mp3,.m4a,.wav,.ogg,.webm,.mp4,.pdf,.hwp,.hwpx,.pptx';
  const SLIDE_MIMES = new Set(['image/png', 'image/jpeg', 'image/gif', 'image/webp']);
  const STATUS_LABEL = {published:'학급 공개', hidden:'숨김', draft:'초안', archived:'보관됨'};
  const STATUS_CLASS = {published:'showcase-badge-published', hidden:'showcase-badge-hidden',
    draft:'showcase-badge-draft', archived:'showcase-badge-archived'};

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);
  const safeList = value => Array.isArray(value) ? value : [];
  const enc = encodeURIComponent;
  const extOf = name => { const at = String(name || '').lastIndexOf('.'); return at < 0 ? '' : String(name).slice(at + 1).toLowerCase(); };
  const sizeLabel = bytes => bytes >= MB ? (bytes / MB).toFixed(1) + 'MB' : Math.max(1, Math.round(bytes / 1024)) + 'KB';
  const mediaUrl = (ctx, id) => '/api/essay/showcase-media?class_id=' + enc(ctx.classId)
    + '&showcase_id=' + enc(ctx.showcaseId) + '&media_id=' + enc(id);
  const mediaQuery = (ctx, id) => '?class_id=' + enc(ctx.classId) + '&showcase_id=' + enc(ctx.showcaseId) + '&media_id=' + enc(id);
  const dateLabel = value => { try { return value ? new Date(value).toLocaleDateString('ko-KR') : ''; } catch (_) { return ''; } };

  function note(parent, message) {
    const box = el('div', message, {className:'utility-notice'});
    parent.append(box);
    return box;
  }

  // Shared modal shell: scroll-safe at 390px, no Esc/outside-click close (keeps typed input), and
  // every blob URL a modal creates is revoked when it closes.
  function createModal(maxWidth) {
    const overlay = el('div', null, {className:'showcase-modal'});
    const box = el('div', null, {className:'showcase-modal-box'});
    if (maxWidth) box.style.maxWidth = maxWidth + 'px';
    overlay.append(box);
    const blobs = new Set();
    return {
      overlay, box,
      track(url) { blobs.add(url); return url; },
      release(url) { if (blobs.delete(url)) URL.revokeObjectURL(url); },
      close() { blobs.forEach(url => URL.revokeObjectURL(url)); blobs.clear(); overlay.remove(); },
      open() { document.body.append(overlay); }
    };
  }

  // ----------------------------------------------------------------- Media display
  function deletedNote(media) {
    return el('p', media.source === 'answer' ? '원본 답안 자료가 삭제되었습니다.' : '첨부 파일을 불러오지 못했습니다.',
      {className:'utility-help showcase-file-error'});
  }

  function renderSlideViewer(host, result) {
    const slides = safeList(result && result.slides);
    host.replaceChildren();
    if (!slides.length) {
      host.append(el('p', '표시할 슬라이드가 없습니다. 내려받아 확인해 주세요.', {className:'utility-help'}));
      return;
    }
    let index = 0;
    const counter = el('span', '', {className:'utility-help'});
    const body = el('div', null, {className:'showcase-slide'});
    const prev = button('이전', () => { if (index > 0) { index -= 1; draw(); } }, true);
    const nextButton = button('다음', () => { if (index < slides.length - 1) { index += 1; draw(); } }, true);
    function draw() {
      const slide = slides[index] || {};
      body.replaceChildren();
      if (slide.title) body.append(el('h4', String(slide.title)));
      safeList(slide.paragraphs).forEach(text => body.append(el('p', String(text))));
      safeList(slide.images).forEach(image => {
        const mime = String(image && image.mime || '').toLowerCase();
        const url = image && image.data_url;
        if (!SLIDE_MIMES.has(mime) || typeof url !== 'string' || !url.startsWith('data:' + mime + ';base64,')) return;
        body.append(el('img', null, {src:url, alt:String(image.name || '슬라이드 그림'), loading:'lazy'}));
      });
      counter.textContent = (index + 1) + ' / ' + slides.length;
      prev.disabled = index === 0;
      nextButton.disabled = index === slides.length - 1;
    }
    const bar = el('div', null, {className:'showcase-actions'});
    bar.append(prev, counter, nextButton);
    host.append(bar, body);
    if (result.images_truncated) host.append(el('p', '용량이 커서 일부 그림은 생략했습니다. 내려받아 확인해 주세요.', {className:'utility-help'}));
    draw();
  }

  function renderMediaGallery(container, ctx, media) {
    container.replaceChildren();
    const list = el('div', null, {className:'showcase-media-list'});
    const zoom = el('div', null, {className:'showcase-zoom', hidden:true});
    container.append(list, zoom);
    safeList(media).forEach(item => {
      const holder = el('div', null, {className:'showcase-media-item'});
      const url = mediaUrl(ctx, item.id);
      const failed = () => { holder.replaceChildren(deletedNote(item)); };
      const label = item.file_name || '첨부';
      if (item.kind === 'image') {
        const image = el('img', null, {alt:item.alt_text || label, loading:'lazy', src:url});
        image.onerror = failed;
        image.onclick = () => {
          zoom.replaceChildren();
          const big = el('img', null, {alt:item.alt_text || label, src:url});
          zoom.append(big, button('목록으로 돌아가기', () => { zoom.hidden = true; list.hidden = false; zoom.replaceChildren(); }, true));
          list.hidden = true; zoom.hidden = false;
        };
        holder.append(image);
      } else if (item.kind === 'audio') {
        const audio = el('audio', null, {controls:true, preload:'none', src:url});
        audio.onerror = failed;
        holder.append(el('span', label + (item.duration_seconds ? ' · ' + formatDuration(item.duration_seconds) : ''), {className:'utility-help'}), audio);
      } else if (item.kind === 'video') {
        const video = el('video', null, {controls:true, preload:'metadata', playsInline:true, src:url});
        video.onerror = failed;
        holder.append(el('span', label + (item.duration_seconds ? ' · ' + formatDuration(item.duration_seconds) : ''), {className:'utility-help'}), video);
      } else {
        const ext = extOf(item.file_name);
        const viewHost = el('div', null, {className:'showcase-doc-host'});
        const actions = el('div', null, {className:'showcase-actions showcase-actions-flush'});
        holder.append(el('span', label + ' (' + sizeLabel(item.byte_size || 0) + ')', {className:'utility-help'}), actions, viewHost);
        if (ext === 'pdf' || ext === 'hwp' || ext === 'hwpx') {
          let toggled = false;
          actions.append(button('보기', () => {
            toggled = !toggled;
            viewHost.replaceChildren();
            if (!toggled) return;
            viewHost.append(el('iframe', null, {className:'showcase-doc-frame', title:'문서 보기',
              src:'/showcase-doc-viewer.html' + mediaQuery(ctx, item.id)}));
          }, true));
        } else if (ext === 'pptx') {
          actions.append(button('보기', async () => {
            viewHost.replaceChildren(el('p', '슬라이드를 불러오는 중입니다.', {className:'utility-help'}));
            try {
              renderSlideViewer(viewHost, await api('showcase-media-slides' + mediaQuery(ctx, item.id)));
            } catch (error) {
              viewHost.replaceChildren(el('p', error.message || '슬라이드를 볼 수 없습니다. 내려받아 확인해 주세요.',
                {className:'utility-help showcase-file-error'}));
            }
          }, true));
        }
        actions.append(el('a', '내려받기', {href:url, download:item.file_name || 'file', className:'showcase-download'}));
      }
      list.append(holder);
    });
    return container;
  }

  function cardThumb(item, cId) {
    if (!item.cover || !item.cover.id) return null;
    const image = el('img', null, {className:'showcase-thumb', alt:'', loading:'lazy',
      src:mediaUrl({classId:cId, showcaseId:item.id}, item.cover.id)});
    image.onerror = () => image.remove();
    return image;
  }

  // Browser-measured length (display only): a video/audio element on an object URL, 5 seconds at most.
  function measureDuration(file, kind) {
    if (kind !== 'video' && kind !== 'audio') return Promise.resolve(0);
    return new Promise(resolve => {
      let url = '';
      let probe = null;
      let timer = 0;
      const done = value => {
        clearTimeout(timer);
        if (probe) { probe.onloadedmetadata = probe.onerror = null; probe.removeAttribute('src'); }
        if (url) URL.revokeObjectURL(url);
        resolve(Number.isFinite(value) && value > 0 ? value : 0);
      };
      try {
        url = URL.createObjectURL(file);
        probe = document.createElement(kind);
        probe.preload = 'metadata';
        probe.onloadedmetadata = () => done(probe.duration);
        probe.onerror = () => done(0);
        timer = setTimeout(() => done(0), 5000);
        probe.src = url;
      } catch (_) { done(0); }
    });
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function showcaseTeacherNavGroups() {
    const groups = baseTeacherNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'class-showcase')) {
      learn.items.push({
        utility: 'class-showcase',
        label: '학급 작품 전시실',
        description: '학생 작품 전시와 댓글 승인'
      });
    }
    return groups;
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function showcaseStudentNavGroups() {
    const groups = baseStudentNav();
    let records = groups.find(group => group.id === 'student-records');
    if (!records) {
      records = {id:'student-records', label:'내 기록·설정', items:[]};
      groups.push(records);
    }
    if (!records.items.some(item => item.utility === 'class-showcase')) {
      records.items.push({
        utility: 'class-showcase',
        label: '우리 반 작품 전시실',
        description: '선생님이 게시한 우리 반 친구들의 작품 감상과 생각 나누기'
      });
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openShowcaseUtilityPanel(kind, group, label) {
    if (kind !== 'class-showcase') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'showcase-page'});
    if (!content) return;
    try {
      if (role === 'student') {
        const app = await renderStudent(content);
        if (app) { const own = cleanup; cleanup = () => { app.destroy(); own(); }; }
      } else {
        const app = await renderTeacher(content);
        const stop = watchClassChange(content, () => openUtilityPanel(kind, group, label));
        const own = cleanup; cleanup = () => { stop(); if (app) app.destroy(); own(); };
      }
    } catch (error) {
      showError(error);
      empty(content, error.message || '작품 전시실을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  // ------------------------------------------------------------------ Modal: hang a work (student work selection or teacher-written, both with file attachments)
  async function showCreateWorkModal(cId, exhibitionId, onSaved) {
    const modal = createModal(550);
    const box = modal.box;
    box.append(el('h2', '작품 걸기'));

    // Mode
    const modeRow = el('div', null, {className:'showcase-radio-row'});
    const radios = {};
    [['student', '학생 작품 선택'], ['teacher', '직접 작성']].forEach(([value, text]) => {
      const radio = el('input', null, {type:'radio', name:'showcaseMode', value, checked: value === 'student'});
      radios[value] = radio;
      modeRow.append(add(el('label', null), radio, el('span', text)));
    });
    box.append(modeRow);
    const studentPane = el('div', null, {className:'showcase-pane'});
    const teacherPane = el('div', null, {className:'showcase-pane', hidden:true});
    const setMode = value => {
      studentPane.hidden = value !== 'student';
      teacherPane.hidden = value !== 'teacher';
    };
    const currentMode = () => radios.teacher.checked ? 'teacher' : 'student';
    radios.student.onchange = () => { if (radios.student.checked) setMode('student'); };
    radios.teacher.onchange = () => { if (radios.teacher.checked) setMode('teacher'); };
    box.append(studentPane, teacherPane);

    // Student work selection
    const stuInput = el('select', null, {name:'showcaseStudent'});
    const workInput = el('select', null, {name:'showcaseWork'});
    const preview = el('pre', '학생을 선택한 뒤 작품을 불러와 주세요.', {className:'showcase-preview'});
    const mediaBox = el('div', null, {className:'showcase-stack', hidden:true});
    let answerChecks = [];
    let reviewedWork = '';
    let reviewedDigest = '';
    const resetReview = () => {
      reviewedWork = ''; reviewedDigest = ''; answerChecks = [];
      mediaBox.replaceChildren(); mediaBox.hidden = true;
    };

    option(stuInput, '', '학생을 선택해 주세요');
    option(workInput, '', '작품을 선택해 주세요');
    studentPane.append(add(el('label', '학생 선택'), stuInput));
    studentPane.append(add(el('label', '성장 기록의 작품'), workInput));
    studentPane.append(el('p', '성장 기록의 답안(글·그림·소리)을 선택합니다. 공개할 내용을 확인한 뒤 저장해 주세요.', {className:'utility-help'}));
    studentPane.append(button('학생 작품 불러오기', async () => {
      resetReview();
      workInput.replaceChildren(); option(workInput, '', '작품을 선택해 주세요');
      preview.textContent = '작품을 선택해 내용을 확인해 주세요.';
      if (!stuInput.value) throw new Error('학생을 선택해 주세요.');
      const selectedStudent = stuInput.value;
      const portfolio = await api('portfolio?class_id=' + enc(cId) + '&student_id=' + enc(selectedStudent));
      if (stuInput.value !== selectedStudent) return;
      const works = safeList(portfolio.version_trajectories);
      works.forEach(item => option(workInput, item.item_id,
        (item.assignment_title || '학생 작품') + ' · 버전 ' + item.version));
      if (!works.length) preview.textContent = '선택할 수 있는 답안 작품이 없습니다.';
    }, true));
    stuInput.onchange = () => { resetReview(); workInput.replaceChildren(); option(workInput, '', '작품을 다시 불러와 주세요'); preview.textContent = '학생 작품 불러오기를 눌러 주세요.'; };
    workInput.onchange = async () => {
      resetReview();
      preview.textContent = '';
      if (!workInput.value || !stuInput.value) return;
      try {
        const selectedStudent = stuInput.value, selectedWork = workInput.value;
        const result = await api('showcase-source-preview?class_id=' + enc(cId) + '&student_id=' + enc(selectedStudent) + '&version_id=' + enc(selectedWork));
        if (stuInput.value !== selectedStudent || workInput.value !== selectedWork) return;
        preview.textContent = result.title + '\n\n' + (result.content_text || '(글 없이 그림·소리로 낸 답안입니다.)');
        reviewedWork = selectedStudent + ':' + selectedWork;
        reviewedDigest = result.source_digest || '';
        const media = safeList(result.media);
        if (media.length) {
          mediaBox.append(el('strong', '함께 전시할 답안 자료', {className:'showcase-strong-small'}));
          media.forEach(item => {
            const check = el('input', null, {type:'checkbox', checked:true, name:'showcaseAnswerMedia', value:item.id});
            const row = el('label', null, {className:'showcase-check-row'});
            row.append(check);
            if (item.kind === 'image') {
              row.append(el('img', null, {alt:'', loading:'lazy', src:'/api/essay/media-download?id=' + enc(item.id)}));
            }
            row.append(el('span', (item.kind === 'audio' ? '소리 · ' : '그림 · ') + (item.file_name || '답안 자료'), {className:'showcase-wrap'}));
            mediaBox.append(row);
            answerChecks.push({id: item.id, check});
          });
          mediaBox.hidden = false;
        }
      } catch (error) { showError(error); }
    };
    studentPane.append(preview, mediaBox);

    // Teacher-written work
    const titleInput = el('input', null, {type:'text', name:'showcaseTitle', maxLength:120, placeholder:'작품 제목'});
    const bodyInput = el('textarea', null, {name:'showcaseBody', rows:6, placeholder:'본문 (파일만 올릴 때는 비워도 됩니다)'});
    teacherPane.append(add(el('label', '제목'), titleInput));
    teacherPane.append(add(el('label', '본문'), bodyInput));

    // Common: attachments
    const fileInput = el('input', null, {type:'file', multiple:true, accept:ACCEPT, name:'showcaseFiles'});
    const fileHelp = el('p', '그림·소리·문서는 5MB, 영상은 50MB까지, 작품당 6개', {className:'utility-help'});
    const uploadStatus = el('p', '', {className:'utility-help'});
    const fileList = el('div', null, {className:'showcase-file-list'});
    box.append(add(el('label', '파일 첨부'), fileInput), fileHelp, uploadStatus, fileList);

    const noteInput = el('textarea', null, {rows: 2, placeholder:'교사 추천 코멘트 (예: 관찰 근거가 매우 뛰어난 작품입니다)'});
    const selStatus = el('select', null);
    selStatus.append(el('option', '초안 저장 (draft)', {value:'draft'}));
    selStatus.append(el('option', '학급에 공개', {value:'published'}));
    box.append(add(el('label', '선생님 추천 말씀'), noteInput));
    box.append(add(el('label', '전시 상태'), selStatus));

    const uploads = [];
    let uploadSeq = 0;
    let running = false;
    let saving = false;
    const liveUploads = () => uploads.filter(item => item.status !== 'error');
    const answerIds = () => answerChecks.filter(item => item.check.checked).map(item => item.id);

    function fileProblem(file) {
      const name = String(file.name || '');
      const ext = extOf(name);
      if (!name || name.length > 150 || /[\\/\r\n\0]/.test(name) || name.startsWith('.')) return '파일 이름을 확인해 주세요.';
      if (!FILE_KINDS[ext]) return '올릴 수 없는 형식입니다. (그림·소리·영상·PDF·한글·PPTX만 가능)';
      const limit = FILE_KINDS[ext] === 'video' ? 50 * MB : 5 * MB;
      if (!file.size) return '빈 파일입니다.';
      if (file.size > limit) return (FILE_KINDS[ext] === 'video' ? '영상은 50MB' : '그림·소리·문서는 5MB') + '까지 올릴 수 있습니다.';
      if (liveUploads().length + answerIds().length >= MEDIA_LIMIT) return '작품당 첨부는 6개까지입니다.';
      return '';
    }

    async function sha256Hex(blob) {
      const subtle = globalThis.crypto && globalThis.crypto.subtle;
      if (!subtle) throw new Error('이 브라우저에서는 파일을 올릴 수 없습니다. 다른 브라우저를 사용해 주세요.');
      const digest = new Uint8Array(await subtle.digest('SHA-256', await blob.arrayBuffer()));
      return Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
    }
    function toBase64(blob) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
        reader.onerror = () => reject(new Error('파일을 읽지 못했습니다.'));
        reader.readAsDataURL(blob);
      });
    }

    function renderFiles() {
      fileList.replaceChildren();
      const total = uploads.filter(item => item.status !== 'error').length;
      const finished = uploads.filter(item => item.status === 'done').length;
      const busy = uploads.some(item => item.status === 'queued' || item.status === 'uploading');
      uploadStatus.textContent = busy ? `올리는 중 ${Math.min(finished + 1, total)}/${total}` : '';
      uploads.forEach(item => {
        const row = el('div', null, {className:'showcase-file-row'});
        if (item.thumb) row.append(el('img', null, {src:item.thumb, alt:''}));
        row.append(el('span', `${item.name} (${sizeLabel(item.size)})`, {className:'showcase-file-name'}));
        const state = item.status === 'error' ? item.message
          : (item.status === 'done' ? '올림 완료'
            : (item.status === 'uploading' ? `올리는 중 (조각 ${item.done}/${item.total || '?'})` : '기다리는 중'));
        row.append(el('span', state, {className:'utility-help' + (item.status === 'error' ? ' showcase-file-error' : '')}));
        row.append(button('빼기', async () => {
          item.cancelled = true;
          uploads.splice(uploads.indexOf(item), 1);
          if (item.thumb) modal.release(item.thumb);
          renderFiles();
          if (item.mediaId) {
            try { await api('showcase-media-discard', {class_id: cId, media_id: item.mediaId}); } catch (error) { /* The server sweeps it after 24 hours. */ }
          }
        }, true));
        fileList.append(row);
      });
    }

    async function uploadOne(item) {
      item.status = 'uploading'; item.done = 0; renderFiles();
      const sha256 = await sha256Hex(item.file);
      const seconds = await measureDuration(item.file, FILE_KINDS[extOf(item.name)]);
      const start = await api('showcase-media-upload-start', {class_id: cId, file_name: item.name, size: item.size, sha256,
        ...(seconds ? {duration_seconds: seconds} : {})});
      item.total = start.total_chunks; renderFiles();
      for (let index = 0; index < start.total_chunks; index += 1) {
        if (item.cancelled) return;
        const piece = item.file.slice(index * start.chunk_size, (index + 1) * start.chunk_size);
        await api('showcase-media-upload-chunk', {session_id: start.session_id, chunk_index: index,
          data_b64: await toBase64(piece), chunk_sha256: await sha256Hex(piece)});
        item.done = index + 1; renderFiles();
      }
      if (item.cancelled) return;
      const result = await api('showcase-media-upload-complete', {session_id: start.session_id});
      item.mediaId = result.media_id;
      item.status = 'done';
      if (item.cancelled) {
        try { await api('showcase-media-discard', {class_id: cId, media_id: item.mediaId}); } catch (error) { /* swept later */ }
      }
    }

    async function runQueue() {
      if (running) return;
      running = true;
      try {
        for (;;) {
          const item = uploads.find(entry => entry.status === 'queued');
          if (!item) break;
          try { await uploadOne(item); } catch (error) {
            item.status = 'error'; item.message = error.message || '올리지 못했습니다.';
          }
          renderFiles();
        }
      } finally { running = false; renderFiles(); }
    }

    fileInput.onchange = () => {
      const picked = Array.from(fileInput.files || []);
      picked.forEach(file => {
        const problem = fileProblem(file);
        const item = {id: ++uploadSeq, file, name: file.name, size: file.size, status: problem ? 'error' : 'queued',
          message: problem, mediaId: '', done: 0, total: 0, cancelled: false, thumb: ''};
        if (!problem && FILE_KINDS[extOf(file.name)] === 'image') item.thumb = modal.track(URL.createObjectURL(file));
        uploads.push(item);
      });
      try { fileInput.value = ''; } catch (_) { /* Some browsers refuse; the next pick still works. */ }
      renderFiles();
      runQueue();
    };

    const students = await api('students?class_id=' + enc(cId));
    safeList(students).forEach(student => option(stuInput, student.id, (student.number || '') + ' ' + (student.name || '학생')));

    const footer = el('div', null, {className:'showcase-actions showcase-actions-end'});
    footer.append(button('취소', async () => {
      const pending = uploads.filter(item => item.mediaId).map(item => item.mediaId);
      uploads.forEach(item => { item.cancelled = true; });
      modal.close();
      await Promise.allSettled(pending.map(id => api('showcase-media-discard', {class_id: cId, media_id: id})));
    }));
    const saveButton = button('저장', async () => {
      if (saving) return;
      if (uploads.some(item => item.status === 'queued' || item.status === 'uploading')) {
        throw new Error('파일을 올리는 중입니다. 끝난 뒤 저장해 주세요.');
      }
      if (uploads.some(item => item.status === 'error')) throw new Error('올리지 못한 파일은 "빼기"로 지운 뒤 저장해 주세요.');
      const uploadIds = uploads.filter(item => item.mediaId).map(item => item.mediaId);
      let payload;
      if (currentMode() === 'teacher') {
        const title = titleInput.value.trim();
        if (!title) throw new Error('작품 제목을 입력해 주세요.');
        if (!bodyInput.value.trim() && !uploadIds.length) throw new Error('본문을 쓰거나 파일을 첨부해 주세요.');
        if (uploadIds.length > MEDIA_LIMIT) throw new Error('작품당 첨부는 6개까지입니다.');
        payload = {class_id: cId, exhibition_id: exhibitionId, author_kind: 'teacher', title, content_text: bodyInput.value.trim(),
          upload_media_ids: uploadIds, teacher_note: noteInput.value.trim(), status: selStatus.value};
      } else {
        if (!workInput.value || !reviewedDigest || reviewedWork !== stuInput.value + ':' + workInput.value) throw new Error('작품 내용을 먼저 확인해 주세요.');
        const chosen = answerIds();
        if (chosen.length + uploadIds.length > MEDIA_LIMIT) throw new Error('작품당 첨부는 6개까지입니다.');
        payload = {class_id: cId, exhibition_id: exhibitionId, author_kind: 'student', student_id: stuInput.value, source_version_id: workInput.value,
          source_digest: reviewedDigest, answer_media_ids: chosen, upload_media_ids: uploadIds,
          teacher_note: noteInput.value.trim(), status: selStatus.value};
      }
      saving = true; saveButton.disabled = true;
      try {
        await api('showcase-item-save', payload);
        notice('전시 작품을 저장했습니다!');
        uploads.forEach(item => { item.cancelled = true; });
        modal.close();
        if (onSaved) await onSaved();
      } finally { saving = false; saveButton.disabled = false; }
    }, true);
    footer.append(saveButton);
    box.append(footer);

    modal.open();
  }

  // ------------------------------------------------------------------ EXHIBIT: shared helpers
  const EX_STATUS_LABEL = {draft:'준비 중', open:'진행 중', closed:'끝남', archived:'보관됨'};
  const THEME_NAMES = [['violet', '보라'], ['pink', '분홍'], ['coral', '산호'], ['green', '초록'], ['blue', '파랑'],
    ['amber', '노랑'], ['teal', '청록'], ['gray', '회색']];
  const UNSORTED = 'unsorted';
  const COVER_LONG_SIDE = 480;
  const COVER_MAX_BYTES = 300 * 1024;
  const exCoverUrl = (cId, exhibitionId) => '/api/essay/showcase-exhibition-cover?class_id=' + enc(cId)
    + '&exhibition_id=' + enc(exhibitionId);
  const reducedMotion = () => {
    try { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); } catch (_) { return false; }
  };
  const schoolYear = () => { const now = new Date(); return now.getMonth() < 2 ? now.getFullYear() - 1 : now.getFullYear(); };
  const periodLabel = ex => {
    const dots = value => String(value || '').replace(/-/g, '.');
    if (ex.starts_on && ex.ends_on) return dots(ex.starts_on) + ' ~ ' + dots(ex.ends_on);
    if (ex.starts_on) return dots(ex.starts_on) + '부터';
    return ex.ends_on ? dots(ex.ends_on) + '까지' : '';
  };
  const statusText = status => ({approved:'승인됨', pending:'승인 대기', rejected:'반려됨', hidden:'숨김'}[status] || status);
  const itemStatusBadge = status => el('span', STATUS_LABEL[status] || '초안',
    {className:'showcase-badge ' + (STATUS_CLASS[status] || STATUS_CLASS.draft)});
  const exStatusBadge = status => el('span', EX_STATUS_LABEL[status] || status || '',
    {className:'showcase-badge showcase-badge-ex-' + (status || 'draft')});
  const blobToBase64 = blob => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
    reader.onerror = () => reject(new Error('파일을 읽지 못했습니다.'));
    reader.readAsDataURL(blob);
  });

  // Cover pictures are made here, in the browser: long side 480px, webp, at most 300KB.
  async function makeCoverBlob(source) {
    let bitmap;
    if (typeof createImageBitmap === 'function') bitmap = await createImageBitmap(source);
    else {
      const url = URL.createObjectURL(source);
      try {
        bitmap = await new Promise((resolve, reject) => {
          const image = new Image();
          image.onload = () => resolve(image);
          image.onerror = () => reject(new Error('그림을 읽지 못했습니다.'));
          image.src = url;
        });
      } finally { URL.revokeObjectURL(url); }
    }
    const width = bitmap.width, height = bitmap.height;
    if (!width || !height) throw new Error('그림을 읽지 못했습니다.');
    const scale = Math.min(1, COVER_LONG_SIDE / Math.max(width, height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    if (bitmap.close) bitmap.close();
    for (const quality of [0.8, 0.6, 0.4]) {
      const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/webp', quality));
      if (!blob || blob.type !== 'image/webp') throw new Error('이 브라우저에서는 표지 그림을 만들 수 없습니다.');
      if (blob.size <= COVER_MAX_BYTES) return blob;
    }
    throw new Error('표지 그림이 너무 커요. 다른 그림을 골라 주세요.');
  }

  // ------------------------------------------------------------------ EXHIBIT: modals
  // Create / edit one exhibition. `ex` is null for a new one. onDone(kind) gets 'saved' | 'archived' | 'deleted'.
  function showExhibitionEditModal(cId, ex, onDone) {
    const modal = createModal(520);
    const box = modal.box;
    box.append(el('h2', ex ? '전시회 고치기' : '새 전시회'));
    const title = el('input', null, {type:'text', name:'exhibitionTitle', maxLength:40, value:ex ? ex.title : '', placeholder:'예: 봄을 그리다'});
    const description = el('textarea', null, {name:'exhibitionDescription', rows:3, maxLength:300, value:ex ? ex.description || '' : '',
      placeholder:'전시회를 소개하는 글 (300자까지)'});
    const starts = el('input', null, {type:'date', name:'exhibitionStarts', value:ex && ex.starts_on || ''});
    const ends = el('input', null, {type:'date', name:'exhibitionEnds', value:ex && ex.ends_on || ''});
    const theme = el('select', null, {name:'exhibitionTheme'});
    THEME_NAMES.forEach(([value, text]) => option(theme, value, text));
    theme.value = ex && ex.theme || 'violet';
    const status = el('select', null, {name:'exhibitionStatus'});
    [['draft', '준비 중 (학생에게 안 보여요)'], ['open', '진행 중 (댓글을 쓸 수 있어요)'], ['closed', '끝남 (볼 수만 있어요)']]
      .forEach(([value, text]) => option(status, value, text));
    status.value = ex ? ex.status : 'draft';
    box.append(add(el('label', '이름'), title), add(el('label', '소개'), description),
      add(el('label', '시작일'), starts), add(el('label', '끝나는 날'), ends),
      add(el('label', '색'), theme));
    if (ex) box.append(add(el('label', '상태'), status));
    const footer = el('div', null, {className:'showcase-actions showcase-actions-end'});
    footer.append(button('취소', () => modal.close()));
    if (ex) {
      footer.append(button('보관', async () => {
        if (!await appConfirm('이 전시회를 보관함으로 옮길까요? 학생에게는 보이지 않습니다.', {okLabel:'보관'})) return;
        await api('showcase-exhibition-status', {class_id:cId, exhibition_id:ex.id, status:'archived'});
        notice('전시회를 보관함으로 옮겼습니다.');
        modal.close();
        onDone('archived');
      }));
      footer.append(button('삭제', async () => {
        if (!await appConfirm('이 전시회를 지울까요? 작품이 없을 때만 지울 수 있습니다.', {okLabel:'삭제', danger:true})) return;
        await api('showcase-exhibition-delete', {class_id:cId, exhibition_id:ex.id});
        notice('전시회를 지웠습니다.');
        modal.close();
        onDone('deleted');
      }));
    }
    let saving = false;
    const save = button('저장', async () => {
      if (saving) return;
      if (!title.value.trim()) throw new Error('전시회 이름을 입력해 주세요.');
      if (starts.value && ends.value && ends.value < starts.value) throw new Error('끝나는 날은 시작일보다 빠를 수 없어요.');
      saving = true; save.disabled = true;
      try {
        const saved = await api('showcase-exhibition-save', {class_id:cId, ...(ex ? {exhibition_id:ex.id} : {}),
          title:title.value.trim(), description:description.value.trim(), starts_on:starts.value || null,
          ends_on:ends.value || null, theme:theme.value});
        let finalStatus = saved.status;
        if (ex && status.value !== ex.status) {
          const result = await api('showcase-exhibition-status', {class_id:cId, exhibition_id:ex.id, status:status.value});
          finalStatus = result.status;
        }
        notice(ex ? '전시회를 고쳤습니다.' : '새 전시회를 만들었습니다. 준비가 끝나면 상태를 \'진행 중\'으로 바꿔 주세요.');
        modal.close();
        onDone('saved', {...saved, status:finalStatus});
      } finally { saving = false; save.disabled = false; }
    }, true);
    footer.append(save);
    box.append(footer);
    modal.open();
  }

  // Pick one of the exhibition's own pictures, or a new picture file, and store it as the cover.
  function showCoverModal(cId, ex, items, onDone) {
    const modal = createModal(560);
    const box = modal.box;
    box.append(el('h2', '표지 정하기'));
    box.append(el('p', '이 전시회에 걸린 그림 하나를 고르거나 새 그림 파일을 골라 주세요. 그림은 작게 줄여서 저장돼요.', {className:'utility-help'}));
    const picks = el('div', null, {className:'showcase-cover-picks'});
    const withCovers = safeList(items).filter(item => item.cover && item.cover.id);
    const preview = el('img', null, {className:'showcase-cover-preview', alt:'표지 미리보기', hidden:true});
    let prepared = null;
    const saveButton = button('표지로 저장', async () => {
      if (!prepared) throw new Error('먼저 표지로 쓸 그림을 골라 주세요.');
      saveButton.disabled = true;
      try {
        await api('showcase-exhibition-cover', {class_id:cId, exhibition_id:ex.id, data_base64:await blobToBase64(prepared)});
        notice('표지를 저장했습니다.');
        modal.close();
        onDone();
      } finally { saveButton.disabled = false; }
    }, true);
    saveButton.disabled = true;
    async function prepare(blob) {
      prepared = null; saveButton.disabled = true; preview.hidden = true;
      prepared = await makeCoverBlob(blob);
      preview.src = modal.track(URL.createObjectURL(prepared));
      preview.hidden = false; saveButton.disabled = false;
    }
    withCovers.forEach(item => {
      const pick = el('button', null, {type:'button', className:'showcase-cover-pick', title:item.title || '작품'});
      pick.append(el('img', null, {alt:item.title || '작품', loading:'lazy', src:mediaUrl({classId:cId, showcaseId:item.id}, item.cover.id)}));
      pick.onclick = async () => {
        try {
          const response = await fetch(mediaUrl({classId:cId, showcaseId:item.id}, item.cover.id), {credentials:'same-origin'});
          if (!response.ok) throw new Error('그림을 불러오지 못했습니다.');
          await prepare(await response.blob());
        } catch (error) { showError(error); }
      };
      picks.append(pick);
    });
    if (withCovers.length) box.append(el('strong', '걸린 그림에서 고르기', {className:'showcase-strong-small'}), picks);
    else box.append(el('p', '아직 그림이 걸린 작품이 없어요. 새 그림 파일을 골라 주세요.', {className:'utility-help'}));
    const file = el('input', null, {type:'file', accept:'.png,.jpg,.jpeg,.webp', name:'exhibitionCoverFile'});
    file.onchange = async () => {
      const picked = file.files && file.files[0];
      if (!picked) return;
      try { await prepare(picked); } catch (error) { showError(error); }
    };
    box.append(add(el('label', '새 그림 파일'), file), preview);
    const footer = el('div', null, {className:'showcase-actions showcase-actions-end'});
    footer.append(button('닫기', () => modal.close()));
    if (ex.has_cover) {
      footer.append(button('표지 지우기', async () => {
        await api('showcase-exhibition-cover', {class_id:cId, exhibition_id:ex.id, clear:true});
        notice('표지를 지웠습니다.');
        modal.close();
        onDone();
      }));
    }
    footer.append(saveButton);
    box.append(footer);
    modal.open();
  }

  async function showMoveModal(cId, item, currentExhibitionId, onDone) {
    const rows = safeList(await api('showcase-exhibitions?class_id=' + enc(cId)))
      .filter(row => row.id !== UNSORTED && row.id !== currentExhibitionId);
    const modal = createModal(460);
    const box = modal.box;
    box.append(el('h2', '다른 전시회로 옮기기'));
    box.append(el('p', item.title || '작품', {className:'utility-help'}));
    const select = el('select', null, {name:'showcaseMoveTarget'});
    option(select, '', '전시회를 골라 주세요');
    rows.forEach(row => option(select, row.id, (row.month_label ? row.month_label + ' ' : '') + row.title + ' (' + (EX_STATUS_LABEL[row.status] || '') + ')'));
    box.append(add(el('label', '옮길 전시회'), select));
    if (!rows.length) box.append(el('p', '옮길 수 있는 다른 전시회가 없어요. 먼저 새 전시회를 만들어 주세요.', {className:'utility-help'}));
    const footer = el('div', null, {className:'showcase-actions showcase-actions-end'});
    footer.append(button('취소', () => modal.close()));
    footer.append(button('옮기기', async () => {
      if (!select.value) throw new Error('옮길 전시회를 골라 주세요.');
      await api('showcase-item-move', {class_id:cId, showcase_id:item.id, exhibition_id:select.value});
      notice('작품을 옮겼습니다.');
      modal.close();
      onDone();
    }, true));
    box.append(footer);
    modal.open();
  }

  // ------------------------------------------------------------------ EXHIBIT: comments (shared by the viewer)
  function renderTeacherComments(container, detail, cId, showcaseId) {
    container.append(el('h3', '학생 댓글 및 승인 관리'));
    const commentsDiv = el('div', null, {className:'showcase-comments-box'});
    container.append(commentsDiv);
    function renderComments() {
      commentsDiv.replaceChildren();
      const comments = safeList(detail.comments);
      if (!comments.length) {
        commentsDiv.append(el('p', '작성된 댓글이 없습니다.', {className:'utility-help'}));
        return;
      }
      comments.forEach(c => {
        const row = el('div', null, {className:'showcase-comment-row ' + (c.status === 'pending' ? 'showcase-comment-pending' : '')});
        const head = el('div', null, {className:'showcase-comment-head'});
        head.append(el('strong', `${c.author_name} (${c.author_role === 'teacher' ? '교사' : '학생'})`));
        head.append(el('span', statusText(c.status), {
          className:'showcase-badge ' + (c.status === 'approved' ? 'showcase-badge-approved' : 'showcase-badge-pending')}));
        row.append(head);
        row.append(el('div', c.content, {className:'showcase-comment-text'}));
        const modActions = el('div', null, {className:'showcase-actions showcase-actions-tight'});
        const moderate = async (action, status) => {
          try {
            await api('showcase-comment-moderate', {class_id:cId, comment_id:c.id, action});
            c.status = status;
            renderComments();
          } catch (e) { showError(e); }
        };
        if (c.status === 'pending') {
          modActions.append(button('승인 (공개)', () => moderate('approve', 'approved'), true));
          modActions.append(button('반려 (비공개)', () => moderate('reject', 'rejected'), true));
        } else if (c.status === 'approved') {
          modActions.append(button('숨기기', () => moderate('hide', 'hidden'), true));
        }
        modActions.append(button('삭제', async () => {
          if (!await appConfirm('댓글을 삭제하시겠습니까?', {okLabel:'삭제', danger:true})) return;
          try {
            await api('showcase-comment-moderate', {class_id:cId, comment_id:c.id, action:'delete'});
            detail.comments = detail.comments.filter(item => item.id !== c.id);
            renderComments();
          } catch (e) { showError(e); }
        }, true));
        row.append(modActions);
        commentsDiv.append(row);
      });
    }
    renderComments();
  }

  function renderStudentComments(container, detail, cId, showcaseId) {
    container.append(el('h3', '친구들의 생각과 응원'));
    const commentsDiv = el('div', null, {className:'showcase-comments-box'});
    container.append(commentsDiv);
    function renderComments() {
      commentsDiv.replaceChildren();
      const comments = safeList(detail.comments);
      if (!comments.length) {
        commentsDiv.append(el('p', detail.exhibition_status === 'closed' ? '등록된 댓글이 없습니다.'
          : '아직 등록된 댓글이 없습니다. 첫 응원의 말을 남겨보세요!', {className:'utility-help'}));
        return;
      }
      comments.forEach(c => {
        const row = el('div', null, {className:'showcase-comment-row ' + (c.status === 'pending' ? 'showcase-comment-pending' : '')});
        const head = el('div', null, {className:'showcase-comment-head'});
        head.append(el('strong', c.author_name));
        if (c.status === 'pending') head.append(el('span', '선생님 확인 중', {className:'showcase-badge showcase-badge-pending'}));
        row.append(head);
        row.append(el('div', c.content, {className:'showcase-comment-text'}));
        if (c.teacher_moderation_note) row.append(el('div', `선생님 조언: ${c.teacher_moderation_note}`, {className:'showcase-comment-advice'}));
        commentsDiv.append(row);
      });
    }
    renderComments();
    if (detail.exhibition_status === 'closed') {
      container.append(el('p', '끝난 전시회라 댓글을 더 쓸 수 없어요.', {className:'utility-help showcase-closed-note'}));
      return;
    }
    const inputSection = el('div', null, {className:'showcase-comment-input'});
    const textarea = el('textarea', null, {rows:2, placeholder:'작품에 대한 생각이나 따뜻한 격려의 말을 적어보세요 (최대 300자)'});
    inputSection.append(textarea);
    const submitBtn = button('댓글 등록', async () => {
      const text = textarea.value.trim();
      if (!text) { appAlert('댓글 내용을 입력해 주세요.'); return; }
      submitBtn.disabled = true;
      try {
        const res = await api('showcase-comment-submit', {class_id:cId, showcase_id:showcaseId, content:text});
        notice(res.message);
        textarea.value = '';
        detail.comments.push({id:res.id, author_name:'나', author_role:'student', content:text, status:'pending'});
        renderComments();
      } catch (e) { showError(e); }
      finally { submitBtn.disabled = false; }
    }, true);
    inputSection.append(add(el('div', null, {className:'showcase-comment-submit'}), submitBtn));
    container.append(inputSection);
  }

  // ------------------------------------------------------------------ SHOWENTER: entering an exhibition (teacher only)
  // The feel (a dark title card, works drifting up both sides, the screen parting down the middle; a card that grows
  // into the next screen) was only studied from Scrolltide's "Intro Loader" and "Zoom Reveal" demo videos. Those are
  // paid components: no code was bought or copied, no WebGL and no outside library is used (Web Animations only).
  const LOGIN_AT_KEY = 'thinkgrow-login-at';
  const INTRO_SEEN_KEY = 'thinkgrow-showcase-intro';
  const ENTER_EASE = 'cubic-bezier(.2,.8,.2,1)';
  const canAnimate = () => typeof document === 'object' && !!document.body && typeof document.body.animate === 'function';
  // '' (reduced motion: neither effect), 'intro' (first time since this login) or 'zoom'. A storage that cannot be read gives 'zoom'.
  function enterEffectKind(reduced) {
    if (reduced) return '';
    try {
      const store = window.sessionStorage;
      const loginAt = String(store.getItem(LOGIN_AT_KEY) || 'tab');
      return store.getItem(INTRO_SEEN_KEY) === loginAt ? 'zoom' : 'intro';
    } catch (_) { return 'zoom'; }
  }
  function markIntroSeen() {
    try {
      const store = window.sessionStorage;
      store.setItem(INTRO_SEEN_KEY, String(store.getItem(LOGIN_AT_KEY) || 'tab'));
    } catch (_) { /* storage blocked: the zoom is used from then on */ }
  }
  const TILE_COUNT = 6;
  const TIMES = {wordGap:120, wordIn:500, tilesFrom:300, tilesFor:1300, splitLong:1700, splitShort:1100, splitLongFor:600, splitShortFor:500};

  /** The intro curtain: title words rise in, up to six works drift up both sides, then two halves part. Returns a controller. */
  function playIntro({title, cId, onEnd}) {
    const veil = el('div', null, {className:'showcase-intro'});
    veil.setAttribute('role', 'presentation');
    const halves = {};
    ['left', 'right'].forEach(side => {
      const half = el('div', null, {className:'showcase-intro-half'});
      half.dataset.side = side;
      halves[side] = half;
      veil.append(half);
    });
    const titleEl = el('p', null, {className:'showcase-intro-title'});
    titleEl.setAttribute('aria-hidden', 'true');
    const wordEls = String(title || '').split(/\s+/).filter(Boolean).map(word => el('span', word, {className:'showcase-intro-word'}));
    titleEl.append(...wordEls);
    const live = el('span', null, {className:'showcase-intro-live'});
    live.setAttribute('aria-live', 'polite');
    veil.append(titleEl, live);
    document.body.append(veil);

    const anims = [];
    const timers = [];
    const startedAt = Date.now();
    let ended = false;
    let skipped = false;
    let scheduled = false;
    let wallHost = null;
    const run = (node, frames, options) => {
      const animation = node.animate(frames, Object.assign({fill:'both'}, options));
      anims.push(animation);
      return animation;
    };
    const later = (fn, ms) => { timers.push(setTimeout(fn, Math.max(0, ms))); };
    timers.push(setTimeout(() => { live.textContent = `「${title}」 전시회에 들어갑니다`; }, 30));
    wordEls.forEach((node, index) => run(node, [{opacity:0, transform:'translateY(.5em)'}, {opacity:1, transform:'none'}],
      {duration:TIMES.wordIn, delay:index * TIMES.wordGap, easing:ENTER_EASE}));

    const focusTitle = () => {
      const heading = wallHost && wallHost.querySelector('.showcase-wall-title');
      if (heading) { heading.tabIndex = -1; try { heading.focus({preventScroll:true}); } catch (_) { heading.focus(); } }
    };
    const onKey = event => {
      if (event.key === 'Escape' || event.key === 'Enter' || event.key === ' ' || event.key === 'Spacebar') {
        event.preventDefault();
        event.stopImmediatePropagation();
        end(true);
      }
    };
    const onClick = event => { event.preventDefault(); end(true); };
    document.addEventListener('keydown', onKey, true);
    veil.addEventListener('click', onClick);

    function teardown() {
      ended = true;
      timers.forEach(clearTimeout);
      document.removeEventListener('keydown', onKey, true);
      veil.removeEventListener('click', onClick);
      veil.remove();
      if (onEnd) onEnd();
    }
    function end(skip) {
      if (ended) return;
      skipped = true;
      if (skip) anims.forEach(animation => { try { animation.finish(); } catch (_) { /* already gone */ } });
      teardown();
      markIntroSeen();
      focusTitle();
    }
    function split(withTiles) {
      if (ended) return;
      const duration = withTiles ? TIMES.splitLongFor : TIMES.splitShortFor;
      run(titleEl, [{opacity:1}, {opacity:0}], {duration:300, easing:'ease-out'});
      run(halves.left, [{transform:'none'}, {transform:'translateX(-100%)'}], {duration, easing:ENTER_EASE});
      run(halves.right, [{transform:'none'}, {transform:'translateX(100%)'}], {duration, easing:ENTER_EASE});
      later(() => end(false), duration + 60);
    }
    function addTiles(urls) {
      const pillars = {};
      ['left', 'right'].forEach(side => {
        pillars[side] = el('div', null, {className:'showcase-intro-pillar'});
        halves[side].append(pillars[side]);
      });
      urls.forEach((url, index) => {
        const side = index % 2 ? 'right' : 'left';
        const row = Math.floor(index / 2);
        const tile = el('div', null, {className:'showcase-intro-tile'});
        tile.style.top = (row * 30 + (side === 'right' ? 15 : 0)) + 'vh';
        const image = el('img', null, {alt:'', src:url});
        image.onerror = () => tile.remove();
        tile.append(image);
        pillars[side].append(tile);
        run(tile, [{transform:'translateY(112vh)'}, {transform:'translateY(-95vh)'}],
          {duration:TIMES.tilesFor, delay:side === 'right' ? 100 : 0, easing:'cubic-bezier(.4,0,.2,1)'});
      });
    }
    return {
      kind:'intro',
      // The wall is drawn behind the curtain (items: the list, or null when it could not be loaded).
      wallReady(items, host) {
        wallHost = host;
        if (ended) { if (skipped) focusTitle(); return; }
        if (scheduled) return;
        scheduled = true;
        const elapsed = Date.now() - startedAt;
        const urls = safeList(items).filter(item => item && item.cover && item.cover.id).slice(0, TILE_COUNT)
          .map(item => mediaUrl({classId:cId, showcaseId:item.id}, item.cover.id));
        if (urls.length) {
          const from = Math.max(TIMES.tilesFrom, elapsed);
          later(() => { if (!ended) addTiles(urls); }, from - elapsed);
          later(() => split(true), Math.max(TIMES.splitLong, from + TIMES.tilesFor + 100) - elapsed);
        } else later(() => split(false), Math.max(TIMES.splitShort, elapsed) - elapsed);
      },
      endFade() {},
      settled:Promise.resolve(),
      cancel() { if (!ended) { anims.forEach(animation => { try { animation.cancel(); } catch (_) { /* gone */ } }); teardown(); } }
    };
  }

  /** The zoom: a copy of the exhibition card (cover, or its theme colour and first letter) grows into the wall's head picture. */
  function playZoom({row, rect, stageEl}) {
    const theme = THEME_NAMES.some(([name]) => name === row.theme) ? row.theme : 'violet';
    const clone = el('div', null, {className:'showcase-zoom showcase-enter-zoom tgx-theme-' + theme});
    clone.setAttribute('aria-hidden', 'true');
    clone.append(el('span', (row.title || '전').trim().slice(0, 1), {className:'showcase-enter-initial'}));
    if (row.has_cover && row.cover_url) {
      const image = el('img', null, {alt:'', src:row.cover_url});
      image.onerror = () => image.remove();
      clone.append(image);
    }
    let from = rect;
    if (!from || !(from.width > 0)) {
      const box = stageEl.getBoundingClientRect();
      from = {left:box.left + box.width / 2 - 80, top:box.top + Math.min(box.height, 400) / 2 - 55, width:160, height:110};
    }
    const place = box => {
      clone.style.left = box.left + 'px'; clone.style.top = box.top + 'px';
      clone.style.width = box.width + 'px'; clone.style.height = box.height + 'px';
    };
    place(from);
    document.body.append(clone);

    const anims = [];
    const handlers = {onEnd:null};
    let cover = null;
    let ended = false;
    let resolveSettled = () => {};
    const settled = new Promise(resolve => { resolveSettled = resolve; });
    const fade = stageEl.animate([{opacity:1}, {opacity:0}], {duration:250, easing:'ease-out', fill:'forwards'});
    fade.onfinish = () => resolveSettled();
    fade.oncancel = () => resolveSettled();
    const endFade = () => { try { fade.cancel(); } catch (_) { /* gone */ } };
    function finish() {
      if (ended) return;
      ended = true;
      anims.forEach(animation => { try { animation.cancel(); } catch (_) { /* gone */ } });
      endFade();
      clone.remove();
      if (cover) cover.style.visibility = '';
      resolveSettled();
      if (handlers.onEnd) handlers.onEnd();
    }
    return {
      kind:'zoom',
      settled,
      endFade,
      set onEnd(fn) { handlers.onEnd = fn; },
      // The wall is drawn (items null: it could not be loaded, so there is nothing to grow into).
      wallReady(items, host) {
        if (ended) return;
        if (!items || !host) { finish(); return; }
        cover = host.querySelector('.showcase-wall-cover');
        const target = (cover || host.querySelector('.showcase-wall-title') || host).getBoundingClientRect();
        if (!(target.width > 0) || !(target.height > 0)) { finish(); return; }
        if (cover) cover.style.visibility = 'hidden';
        // The rest of the wall comes in from 0.35s (the target was measured above, before it is moved).
        Array.from(host.children).forEach(node => anims.push(node.animate(
          [{opacity:0, transform:'translateY(8px)'}, {opacity:1, transform:'none'}],
          {duration:350, delay:350, easing:'ease-out', fill:'backwards'})));
        let frames;
        if (cover) {
          // The one copy changes its own box (not a scale), so the picture keeps its proportions (object-fit: cover).
          const box = r => ({left:r.left + 'px', top:r.top + 'px', width:r.width + 'px', height:r.height + 'px'});
          frames = [Object.assign(box(from), {borderRadius:'12px'}), Object.assign(box(target), {borderRadius:'16px'})];
        } else {
          // No head picture: the copy shrinks (same proportions) into the title's place and fades out.
          const shrink = Math.min(1, target.height / from.height);
          frames = [{transform:'none', opacity:1}, {transform:`translate(${target.left - from.left}px,${target.top - from.top}px) scale(${shrink})`, opacity:0}];
        }
        const grow = clone.animate(frames, {duration:700, easing:ENTER_EASE, fill:'both'});
        anims.push(grow);
        grow.onfinish = finish;
      },
      cancel() { finish(); }
    };
  }

  // ------------------------------------------------------------------ EXHIBIT: the three-step app
  // 1) wheel of exhibitions  2) wall of works  3) one work. State lives here; the wheel only draws.
  function createExhibitionApp({root, teacher, classId:cId, className}) {
    const state = {stage:'wheel', tab:'active', exhibition:null, wallView:'active', items:[], index:0, progress:null};
    const host = el('div', null, {className:'showcase-app'});
    const crumbs = el('nav', null, {className:'showcase-crumbs'});
    crumbs.setAttribute('aria-label', '현재 위치');
    const stageHost = el('div', null, {className:'showcase-stage'});
    host.append(crumbs, stageHost);
    root.append(host);
    let wheel = null;
    let destroyed = false;
    let token = 0;
    let detailToken = 0;
    let fx = null;                 // SHOWENTER: the running intro or zoom
    const cancelFx = () => { if (fx) { const running = fx; fx = null; running.cancel(); } };
    let observers = [];

    const releaseWheel = () => {
      if (wheel) { state.progress = wheel.getProgress(); wheel.destroy(); wheel = null; }
      observers.forEach(observer => observer.disconnect());
      observers = [];
    };
    function enterStage(stage, ownFx) {
      if (!ownFx) cancelFx();
      releaseWheel();
      state.stage = stage;
      stageHost.replaceChildren();
      stageHost.dataset.stage = stage;
      stageHost.dataset.reduced = reducedMotion() ? 'true' : 'false';
      stageHost.classList.remove('showcase-stage-in');
      void stageHost.offsetWidth;
      if (!ownFx) stageHost.classList.add('showcase-stage-in');   // the intro and the zoom replace this entrance
      renderCrumbs();
    }
    function renderCrumbs() {
      crumbs.replaceChildren();
      const parts = [];
      const asLink = (text, action) => { const link = el('button', text, {type:'button', className:'showcase-crumb'}); link.onclick = action; return link; };
      if (state.stage === 'wheel') parts.push(el('span', '전시회', {className:'showcase-crumb showcase-crumb-here'}));
      else parts.push(asLink('전시회', () => toWheel().catch(showError)));
      if (state.stage !== 'wheel' && state.exhibition) {
        if (state.stage === 'wall') parts.push(el('span', state.exhibition.title, {className:'showcase-crumb showcase-crumb-here'}));
        else parts.push(asLink(state.exhibition.title, () => toWall().catch(showError)));
      }
      if (state.stage === 'view') {
        const item = state.items[state.index] || {};
        parts.push(el('span', (item.author_label || item.student_name || '학생') + '의 작품', {className:'showcase-crumb showcase-crumb-here'}));
      }
      parts.forEach((part, index) => {
        if (index) {
          const sep = el('span', '›', {className:'showcase-crumb-sep'});
          sep.setAttribute('aria-hidden', 'true');
          crumbs.append(sep);
        }
        crumbs.append(part);
      });
    }
    const stageUp = () => {
      if (state.stage === 'view') toWall().catch(showError);
      else if (state.stage === 'wall') toWheel().catch(showError);
    };
    const typing = target => !!(target && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName || ''));
    const onKey = event => {
      if (destroyed || document.querySelector('.showcase-modal') || (fx && fx.kind === 'intro')) return;
      if (event.key === 'Escape' && state.stage !== 'wheel') { event.preventDefault(); stageUp(); return; }
      if (state.stage === 'view' && !typing(event.target)) {
        if (event.key === 'ArrowRight') { event.preventDefault(); step(1); }
        else if (event.key === 'ArrowLeft') { event.preventDefault(); step(-1); }
      }
    };
    document.addEventListener('keydown', onKey);

    // -- stage 1 --------------------------------------------------------------------
    async function toWheel() {
      const mine = ++token;
      enterStage('wheel');
      stageHost.append(el('p', '전시회를 불러오는 중입니다.', {className:'utility-help'}));
      let rows;
      try {
        rows = safeList(await api('showcase-exhibitions?class_id=' + enc(cId) + '&view=' + state.tab));
      } catch (error) {
        if (mine === token && !destroyed) { stageHost.replaceChildren(el('p', error.message || '전시회를 불러오지 못했습니다.')); }
        return;
      }
      if (mine !== token || destroyed) return;
      stageHost.replaceChildren();
      const bar = el('div', null, {className:'showcase-actions showcase-actions-flush'});
      if (teacher) {
        const tabs = el('div', null, {className:'showcase-tabs'});
        tabs.setAttribute('role', 'tablist');
        [['active', '전시회'], ['archived', '보관함']].forEach(([key, text]) => {
          const tab = el('button', text, {type:'button', className:'showcase-tab'});
          tab.setAttribute('role', 'tab');
          tab.setAttribute('aria-selected', key === state.tab ? 'true' : 'false');
          tab.onclick = () => { if (state.tab !== key) { state.tab = key; toWheel().catch(showError); } };
          tabs.append(tab);
        });
        bar.append(tabs, button('새 전시회', () => showExhibitionEditModal(cId, null, () => toWheel().catch(showError)), true));
        stageHost.append(bar);
      }
      if (!rows.length) {
        const message = state.tab === 'archived' ? '보관된 전시회가 없습니다.'
          : (teacher ? '아직 전시회가 없어요.' : '아직 열린 전시회가 없어요');
        stageHost.append(el('p', message, {className:'utility-help showcase-empty'}));
        if (teacher && state.tab === 'active') {
          stageHost.append(button('첫 전시회 만들기', () => showExhibitionEditModal(cId, null, () => toWheel().catch(showError)), true));
        }
        return;
      }
      if (state.tab === 'archived') {
        const list = el('ul', null, {className:'showcase-ex-list'});
        rows.forEach(row => {
          const entry = el('li', null, {className:'showcase-ex-row'});
          entry.append(el('strong', row.title), el('span', `작품 ${row.item_count || 0}점`, {className:'utility-help'}));
          entry.append(button('복원', async () => {
            const result = await api('showcase-exhibition-status', {class_id:cId, exhibition_id:row.id, status:'restore'});
            notice((EX_STATUS_LABEL[result.status] || '') + ' 상태로 복원했습니다.');
            await toWheel();
          }, true), button('삭제', async () => {
            if (!await appConfirm('이 전시회를 지울까요? 작품이 없을 때만 지울 수 있습니다.', {okLabel:'삭제', danger:true})) return;
            await api('showcase-exhibition-delete', {class_id:cId, exhibition_id:row.id});
            notice('전시회를 지웠습니다.');
            await toWheel();
          }, true));
          list.append(entry);
        });
        stageHost.append(list);
        return;
      }
      const wheelHost = el('div', null, {className:'showcase-wheel-host'});
      stageHost.append(wheelHost);
      const wheelItems = rows.map(row => ({...row, cover_url:row.has_cover ? exCoverUrl(cId, row.id) : ''}));
      const api_ = window.TGExhibitionWheel;
      if (!api_) {
        // No wheel component (very old shell): the plain list still works.
        const list = el('ul', null, {className:'showcase-ex-list'});
        wheelItems.forEach(row => {
          const entry = el('li', null, {className:'showcase-ex-row'});
          entry.append(exStatusBadge(row.status), el('strong', row.title), el('span', `작품 ${row.item_count || 0}점`, {className:'utility-help'}));
          entry.append(button('들어가기', () => openExhibition(row), true));
          list.append(entry);
        });
        wheelHost.append(list);
        return;
      }
      wheel = api_.mount(wheelHost, wheelItems, {
        reducedMotion:reducedMotion(),
        centerLabel:`${className || '우리 반'} · ${schoolYear()} 전시회`,
        mode:teacher ? 'stack' : 'drum',
        progress:typeof state.progress === 'number' ? state.progress : undefined,
        onEnter:(item, index, from) => { state.progress = wheel.getProgress(); openExhibition(item, from); },
        renderExtras:teacher ? (item, actions) => {
          if (item.id !== UNSORTED) actions.append(button('편집', () => showExhibitionEditModal(cId, item, () => toWheel().catch(showError)), true));
        } : undefined
      });
      // Coming back from a deeper step: keep the keyboard where the person was.
      if (typeof state.progress === 'number') wheel.focus();
    }

    // -- stage 2 --------------------------------------------------------------------
    // `from` is what the stack slider hands over ({card, rect}). The teacher's first entry since login gets the
    // intro, later ones the zoom, and reduced motion neither (it keeps the plain fade).
    function openExhibition(row, from) {
      state.exhibition = row;
      state.wallView = 'active';
      const kind = teacher && canAnimate() ? enterEffectKind(reducedMotion()) : '';
      toWall(kind ? {kind, from} : null).catch(showError);
    }
    function startEnterFx(plan, ex) {
      let ctrl = null;
      // Keep the stage as tall as it is now while the effect runs (it is emptied and refilled), so the page behind never shrinks.
      stageHost.style.minHeight = Math.ceil(stageHost.getBoundingClientRect().height) + 'px';
      const onEnd = () => { stageHost.style.minHeight = ''; if (fx === ctrl) fx = null; };
      if (plan.kind === 'intro') ctrl = playIntro({title:ex.title, cId, onEnd});
      else {
        ctrl = playZoom({row:ex, rect:plan.from && plan.from.rect, stageEl:stageHost});
        ctrl.onEnd = onEnd;
      }
      fx = ctrl;
      return ctrl;
    }

    async function toWall(plan) {
      const mine = ++token;
      const ex = state.exhibition;
      cancelFx();
      const fxc = plan ? startEnterFx(plan, ex) : null;
      const zoom = !!fxc && fxc.kind === 'zoom';
      if (!zoom) {
        enterStage('wall', fxc);
        stageHost.append(el('p', '작품을 불러오는 중입니다.', {className:'utility-help'}));
      }
      let items;
      try {
        items = safeList(await api('showcase-items?class_id=' + enc(cId) + '&exhibition_id=' + enc(ex.id)
          + (teacher ? '&view=' + state.wallView : '')));
      } catch (error) {
        if (mine === token && !destroyed) {
          if (zoom) { fxc.endFade(); enterStage('wall', fxc); }
          stageHost.replaceChildren(el('p', error.message || '작품 목록을 불러오지 못했습니다.'));
          if (fxc) fxc.wallReady(null, stageHost);
        }
        return;
      }
      if (mine !== token || destroyed) return;
      if (zoom) {
        await fxc.settled;           // the wheel has faded and the list has arrived: now the wall is drawn
        if (mine !== token || destroyed) return;
        fxc.endFade();
        enterStage('wall', fxc);
      }
      state.items = items;
      stageHost.replaceChildren();
      const wallDrawn = () => { if (fxc && fx === fxc) fxc.wallReady(items, stageHost); };
      const editable = teacher && ex.id !== UNSORTED && ex.status !== 'archived';

      const head = el('header', null, {className:'showcase-wall-head'});
      if (teacher && ex.has_cover && ex.id !== UNSORTED) {
        head.classList.add('showcase-wall-head-cover');
        const coverBox = el('div', null, {className:'showcase-wall-cover'});
        const coverImage = el('img', null, {alt:'', src:exCoverUrl(cId, ex.id)});
        coverImage.onerror = () => coverBox.remove();
        coverBox.append(coverImage);
        head.append(coverBox);
      }
      const meta = el('div', null, {className:'showcase-wall-meta'});
      if (ex.month_label) meta.append(el('span', ex.month_label, {className:'showcase-wall-month'}));
      meta.append(exStatusBadge(ex.status));
      head.append(meta, el('h2', ex.title, {className:'showcase-wall-title'}));
      const period = periodLabel(ex);
      head.append(el('p', [period, `작품 ${items.length}점`].filter(Boolean).join(' · '), {className:'utility-help showcase-wall-sub'}));
      if (ex.description) head.append(el('p', ex.description, {className:'showcase-wall-desc'}));
      if (teacher && ex.id !== UNSORTED) {
        const tools = el('div', null, {className:'showcase-actions showcase-actions-flush'});
        if (editable) tools.append(button('작품 걸기', () => showCreateWorkModal(cId, ex.id, () => toWall()), true));
        tools.append(button('전시회 편집', () => showExhibitionEditModal(cId, ex, async (kind, saved) => {
          if (kind === 'saved' && saved) state.exhibition = {...ex, ...saved};
          if (kind === 'saved') await toWall(); else await toWheel();
        })));
        tools.append(button('표지 정하기', () => showCoverModal(cId, ex, items, async () => {
          const rows = safeList(await api('showcase-exhibitions?class_id=' + enc(cId) + '&view=' + (ex.status === 'archived' ? 'archived' : 'active')));
          state.exhibition = rows.find(row => row.id === ex.id) || ex;
          await toWall();
        })));
        head.append(tools);
      }
      stageHost.append(head);

      if (teacher) {
        const tabs = el('div', null, {className:'showcase-tabs'});
        tabs.setAttribute('role', 'tablist');
        [['active', '전시 중'], ['archived', '보관함']].forEach(([key, text]) => {
          const tab = el('button', text, {type:'button', className:'showcase-tab'});
          tab.setAttribute('role', 'tab');
          tab.setAttribute('aria-selected', key === state.wallView ? 'true' : 'false');
          tab.onclick = () => { if (state.wallView !== key) { state.wallView = key; toWall().catch(showError); } };
          tabs.append(tab);
        });
        stageHost.append(tabs);
      }

      if (!items.length) {
        stageHost.append(el('p', state.wallView === 'archived' ? '보관함이 비어 있습니다.' : '아직 걸린 작품이 없어요', {className:'utility-help showcase-empty'}));
        if (editable && state.wallView === 'active') {
          stageHost.append(button('작품 걸기', () => showCreateWorkModal(cId, ex.id, () => toWall()), true));
        }
        wallDrawn();
        return;
      }
      const wall = el('div', null, {className:'showcase-wall'});
      items.forEach((item, index) => wall.append(wallCell(item, index, ex)));
      stageHost.append(wall);
      wallDrawn();
    }

    // One cell: the work at its own proportions, then a small label. The row span is measured from the content.
    function wallCell(item, index, ex) {
      const cell = el('div', null, {className:'showcase-cell'});
      const inner = el('div', null, {className:'showcase-cell-inner'});
      cell.append(inner);
      const kinds = safeList(item.media_kinds);
      const art = el('button', null, {type:'button', className:'showcase-art'});
      art.setAttribute('aria-label', (item.title || '작품') + ' 보기');
      art.onclick = () => { state.index = index; toViewer().catch(showError); };
      if (item.cover && item.cover.id) {
        art.classList.add('is-pending');
        const image = el('img', null, {alt:'', loading:'lazy', decoding:'async',
          src:mediaUrl({classId:cId, showcaseId:item.id}, item.cover.id)});
        image.onload = () => { art.classList.remove('is-pending'); fit(); };
        image.onerror = () => { image.remove(); art.classList.remove('is-pending'); art.classList.add('showcase-art-paper'); art.append(el('strong', item.title || '작품')); fit(); };
        art.append(image);
        if (kinds.includes('video')) art.append(el('span', item.video_seconds ? '▶ ' + formatDuration(item.video_seconds) : '▶', {className:'showcase-art-play'}));
      } else if (kinds.includes('video') || kinds.includes('audio') || kinds.includes('document')) {
        art.classList.add('showcase-art-icon');
        art.append(el('span', kinds.includes('video') ? (item.video_seconds ? '▶ ' + formatDuration(item.video_seconds) : '▶') : (kinds.includes('audio') ? '소리' : '문서'), {className:'showcase-art-glyph'}),
          el('strong', item.title || '작품'));
      } else {
        art.classList.add('showcase-art-paper');
        art.append(el('strong', item.title || '작품'));
        if (item.content_preview) art.append(el('span', item.content_preview, {className:'showcase-art-text'}));
      }
      inner.append(art);
      const byline = item.author_label || item.student_name || '학생';
      inner.append(el('div', (item.title || '작품') + ' · ' + byline, {className:'showcase-cell-label'}));
      if (teacher && item.status === 'archived' && item.archived_at) {
        inner.append(el('div', `보관일: ${dateLabel(item.archived_at)}`, {className:'showcase-cell-label'}));
      }
      if (teacher) {
        const status = item.status || 'draft';
        const actions = el('div', null, {className:'showcase-actions showcase-actions-tight showcase-cell-actions'});
        actions.append(itemStatusBadge(status));
        if (status === 'archived') {
          actions.append(button('복원', async () => {
            const result = await api('showcase-item-status', {class_id:cId, showcase_id:item.id, status:'restore'});
            notice(result.status === 'hidden' ? '숨김 상태로 복원했습니다.' : (result.status === 'draft' ? '초안으로 복원했습니다.' : '복원했습니다.'));
            await toWall();
          }, true));
        } else {
          actions.append(button('상세 및 댓글 검토', () => { state.index = index; toViewer().catch(showError); }, true));
          const next = status === 'published' ? 'hidden' : 'published';
          actions.append(button(status === 'published' ? '전시 숨김' : '학급에 공개', async () => {
            await api('showcase-item-status', {class_id:cId, showcase_id:item.id, status:next});
            notice(next === 'published' ? '학급에 공개했습니다!' : '작품을 숨김 처리했습니다.');
            await toWall();
          }, true));
          actions.append(button('보관', async () => {
            if (!await appConfirm('이 작품을 보관함으로 옮길까요? 학생에게는 보이지 않습니다.', {okLabel:'보관'})) return;
            await api('showcase-item-status', {class_id:cId, showcase_id:item.id, status:'archived'});
            notice('작품을 보관함으로 옮겼습니다.');
            await toWall();
          }, true));
          actions.append(button('다른 전시회로 옮기기', () => showMoveModal(cId, item, ex.id, () => toWall()), true));
        }
        inner.append(actions);
      }
      function fit() {
        const height = inner.getBoundingClientRect().height;
        if (height > 0) cell.style.gridRowEnd = 'span ' + Math.max(1, Math.ceil((height + 12) / 8));
      }
      if (typeof ResizeObserver === 'function') {
        const observer = new ResizeObserver(fit);
        observer.observe(inner);
        observers.push(observer);
      }
      return cell;
    }

    // -- stage 3 --------------------------------------------------------------------
    async function toViewer() {
      enterStage('view');
      view2 = null;
      await showItem(state.index);
    }

    function step(delta) {
      const next = state.index + delta;
      if (state.stage !== 'view' || next < 0 || next >= state.items.length) return;
      state.index = next;
      showItem(next).catch(showError);
    }

    // SHOWVIEW: the teacher's one-work view. Reference (feel only, nothing copied; the part is paid): Scrolltide "Hover Tabs".
    // The skeleton (list, frame, info, body, comments) is built once; moving to another work only swaps the picked row, the
    // frame picture (a two-layer cross-fade), the info, the body and the comments. Hovering a row previews its picture only.
    let view2 = null;
    const authorOf = item => item.author_label || item.student_name || '학생';
    const wide = () => { try { return !!(window.matchMedia && window.matchMedia('(min-width:701px)').matches); } catch (_) { return true; } };
    function frameSpec(item) {
      const kinds = safeList(item.media_kinds);
      const title = item.title || '작품';
      if (item.cover && item.cover.id) return {key:'img:' + item.id + ':' + item.cover.id, src:mediaUrl({classId:cId, showcaseId:item.id}, item.cover.id), title};
      if (kinds.includes('video') || kinds.includes('audio') || kinds.includes('document')) {
        return {key:'icon:' + item.id, title, glyph:kinds.includes('video') ? (item.video_seconds ? '▶ ' + formatDuration(item.video_seconds) : '▶') : (kinds.includes('audio') ? '소리' : '문서')};
      }
      return {key:'paper:' + item.id, title, text:item.content_preview || ''};
    }
    function paperNode(spec) {
      const node = el('div', null, {className:spec.glyph ? 'showcase-art-icon' : 'showcase-art-paper'});
      if (spec.glyph) node.append(el('span', spec.glyph, {className:'showcase-art-glyph'}));
      node.append(el('strong', spec.title || '작품'));
      if (spec.text) node.append(el('span', spec.text, {className:'showcase-art-text'}));
      return node;
    }

    function buildView2() {
      stageHost.replaceChildren();
      const shell = el('div', null, {className:'showcase-view2'});
      const list = el('div', null, {className:'showcase-view2-list'});
      list.setAttribute('role', 'listbox');
      list.setAttribute('aria-label', '작품 목록');
      const frame = el('div', null, {className:'showcase-view2-frame'});
      const stage = el('div', null, {className:'showcase-view2-stage'});
      const slots = [el('div', null, {className:'showcase-view2-layer'}), el('div', null, {className:'showcase-view2-layer'})];
      stage.append(...slots);
      frame.append(stage);
      const info = el('div', null, {className:'showcase-view2-info'});
      const body = el('div', null, {className:'showcase-view2-body'});
      const live = el('p', null, {className:'showcase-view2-live'});
      live.setAttribute('aria-live', 'polite');
      live.setAttribute('aria-atomic', 'true');
      const comments = el('section', null, {className:'showcase-viewer-comments'});

      // info (kept; only its text changes)
      const titleEl = el('h2', null, {className:'showcase-viewer-title'});
      const byEl = el('p', null, {className:'utility-help showcase-item-by'});
      const badgeHold = el('div');
      const descEl = el('p', null, {className:'utility-help'});
      const noteEl = el('div', null, {className:'showcase-item-note'});
      const loadingEl = el('p', '작품을 불러오는 중입니다.', {className:'utility-help'});
      const nav = el('div', null, {className:'showcase-viewer-nav'});
      const prev = button('이전 작품', () => step(-1), true);
      const nextButton = button('다음 작품', () => step(1), true);
      const count = el('span', null, {className:'showcase-viewer-count'});
      nav.append(prev, count, nextButton);
      info.append(titleEl, byEl, badgeHold, descEl, noteEl, loadingEl, nav);
      shell.append(list, frame, info, body, live);

      // cross-fade: the new picture goes into the hidden layer and fades in once decoded; the last request wins
      let front = 0, shownKey = '', wantedKey = '', fadeToken = 0;
      async function setFrame(spec) {
        if (spec.key === wantedKey) return;
        wantedKey = spec.key;
        const mine = ++fadeToken;
        if (spec.key === shownKey) {
          slots[front].classList.add('is-on');
          slots[1 - front].classList.remove('is-on');
          return;
        }
        const back = slots[1 - front];
        let ratio = '4 / 3';
        let node;
        if (spec.src) {
          const image = el('img', null, {alt:spec.title, decoding:'async'});
          image.src = spec.src;
          try {
            if (image.decode) await image.decode();
            else await new Promise((resolve, reject) => { image.onload = resolve; image.onerror = reject; });
            if (image.naturalWidth && image.naturalHeight) ratio = image.naturalWidth + ' / ' + image.naturalHeight;
            node = image;
          } catch (_) {
            node = paperNode({title:spec.title});
          }
          if (mine !== fadeToken || destroyed) return;
        } else {
          node = paperNode(spec);
        }
        back.replaceChildren(node);
        stage.style.aspectRatio = ratio;
        back.classList.add('is-on');
        slots[front].classList.remove('is-on');
        front = 1 - front;
        shownKey = spec.key;
      }

      const rows = state.items.map((item, i) => {
        const row = el('button', null, {type:'button', className:'showcase-view2-row', id:'showcase-view2-opt-' + i});
        row.setAttribute('role', 'option');
        row.setAttribute('aria-selected', 'false');
        row.tabIndex = -1;
        row.setAttribute('aria-label', (item.title || '작품') + ', ' + authorOf(item));
        const head = el('span', null, {className:'showcase-view2-head'});
        const thumb = el('span', null, {className:'showcase-view2-thumb'});
        if (item.cover && item.cover.id) {
          thumb.append(el('img', null, {alt:'', loading:'lazy', decoding:'async', src:mediaUrl({classId:cId, showcaseId:item.id}, item.cover.id)}));
        }
        head.append(el('span', String(i + 1), {className:'showcase-view2-num'}), thumb, el('span', item.title || '작품', {className:'showcase-view2-name'}));
        const tab = el('span', null, {className:'showcase-view2-tab'});
        const tabIn = el('span', null, {className:'showcase-view2-tab-in'});
        const tabText = el('span', item.content_preview || '', {className:'showcase-view2-tab-text'});
        tabIn.append(el('strong', authorOf(item)), tabText);
        tab.append(tabIn);
        row.append(head, tab);
        row.onclick = () => { if (i !== state.index) { state.index = i; showItem(i).catch(showError); } };
        row.onmouseenter = () => { if (wide()) setFrame(frameSpec(item)); };
        list.append(row);
        return {row, item, tabText};
      });
      list.addEventListener('mouseleave', () => { if (wide() && state.items[state.index]) setFrame(frameSpec(state.items[state.index])); });
      list.addEventListener('keydown', event => {
        const at = rows.findIndex(entry => entry.row === document.activeElement);
        if (at < 0) return;
        const horizontal = !wide();
        let to = -1;
        if (event.key === 'ArrowDown' || (horizontal && event.key === 'ArrowRight')) to = Math.min(rows.length - 1, at + 1);
        else if (event.key === 'ArrowUp' || (horizontal && event.key === 'ArrowLeft')) to = Math.max(0, at - 1);
        else if (event.key === 'Home') to = 0;
        else if (event.key === 'End') to = rows.length - 1;
        else return;
        event.preventDefault();
        event.stopPropagation();
        rows.forEach(entry => { entry.row.tabIndex = -1; });
        rows[to].row.tabIndex = 0;
        rows[to].row.focus();
      });

      // swipe on the frame and the body: horizontal travel of 40px or more, and more horizontal than vertical
      let start = null;
      [frame, body].forEach(target => {
        target.addEventListener('pointerdown', event => { start = {x:event.clientX, y:event.clientY}; });
        target.addEventListener('pointerup', event => {
          if (!start) return;
          const dx = event.clientX - start.x, dy = event.clientY - start.y;
          start = null;
          if (Math.abs(dx) >= 40 && Math.abs(dx) > Math.abs(dy)) step(dx < 0 ? 1 : -1);
        });
        target.addEventListener('pointercancel', () => { start = null; });
      });
      if (typeof ResizeObserver === 'function') {
        const observer = new ResizeObserver(() => { const h = frame.getBoundingClientRect().height; if (h > 0) shell.style.setProperty('--v2-frame-h', Math.round(h) + 'px'); });
        observer.observe(frame);
        observers.push(observer);
      }
      stageHost.append(shell, comments);

      let picked = -1;
      return {
        shell, comments,
        select(index, first) {
          const item = state.items[index];
          if (picked >= 0 && rows[picked]) rows[picked].tabText.textContent = rows[picked].item.content_preview || '';
          picked = index;
          rows.forEach((entry, i) => {
            entry.row.setAttribute('aria-selected', i === index ? 'true' : 'false');
            entry.row.tabIndex = i === index ? 0 : -1;
          });
          setFrame(frameSpec(item));
          const behavior = first || reducedMotion() ? 'auto' : 'smooth';
          try { rows[index].row.scrollIntoView(wide() ? {block:'nearest', behavior} : {block:'nearest', inline:'center', behavior}); } catch (_) { /* none */ }
          titleEl.textContent = item.title || '작품';
          byEl.textContent = '작성: ' + authorOf(item);
          badgeHold.replaceChildren(itemStatusBadge(item.status || 'draft'));
          descEl.textContent = state.exhibition && state.exhibition.description ? state.exhibition.description : '';
          descEl.hidden = !descEl.textContent;
          noteEl.textContent = '';
          noteEl.hidden = true;
          loadingEl.hidden = false;
          count.textContent = (index + 1) + ' / ' + state.items.length;
          prev.disabled = index === 0;
          nextButton.disabled = index === state.items.length - 1;
          body.replaceChildren();
          comments.replaceChildren();
          live.textContent = (index + 1) + ' / ' + state.items.length + ', ' + (item.title || '작품') + ', ' + authorOf(item);
        },
        fill(detail, index) {
          loadingEl.hidden = true;
          titleEl.textContent = detail.title || titleEl.textContent;
          byEl.textContent = '작성: ' + (detail.author_label || detail.student_name || '학생');
          badgeHold.replaceChildren(itemStatusBadge(detail.status || 'draft'));
          if (detail.teacher_note) {
            noteEl.textContent = `선생님 말씀: ${detail.teacher_note}`;
            noteEl.hidden = false;
            if (rows[index]) rows[index].tabText.textContent = noteEl.textContent;
          }
          body.replaceChildren();
          if (detail.content_text) body.append(el('div', detail.content_text, {className:'showcase-detail-body'}));
          // the frame already shows the cover picture, so the gallery gets the other attachments only
          const coverId = state.items[index].cover && state.items[index].cover.id;
          const rest = safeList(detail.media).filter(media => !(coverId && media.id === coverId));
          if (rest.length) body.append(renderMediaGallery(el('div', null, {className:'showcase-film'}), {classId:cId, showcaseId:state.items[index].id}, rest));
        },
        failed(message) { loadingEl.hidden = true; body.replaceChildren(el('p', message || '작품을 불러오지 못했습니다.')); }
      };
    }

    async function showItemTeacher(index) {
      const mine = ++detailToken;
      const item = state.items[index];
      const first = !view2 || !view2.shell.isConnected;
      if (first) view2 = buildView2();
      const v = view2;
      v.select(index, first);
      renderCrumbs();
      let detail;
      try {
        detail = await api('showcase-item-detail?class_id=' + enc(cId) + '&showcase_id=' + enc(item.id));
      } catch (error) {
        if (mine === detailToken && !destroyed) v.failed(error.message);
        return;
      }
      if (mine !== detailToken || destroyed || state.stage !== 'view' || v !== view2) return;
      v.fill(detail, index);
      renderTeacherComments(v.comments, detail, cId, item.id);
    }

    function showItem(index) {
      return teacher ? showItemTeacher(index) : showItemStudent(index);
    }

    async function showItemStudent(index) {
      const mine = ++detailToken;
      const item = state.items[index];
      stageHost.replaceChildren(el('p', '작품을 불러오는 중입니다.', {className:'utility-help'}));
      renderCrumbs();
      let detail;
      try {
        detail = await api('showcase-item-detail?class_id=' + enc(cId) + '&showcase_id=' + enc(item.id));
      } catch (error) {
        if (mine === detailToken && !destroyed) stageHost.replaceChildren(el('p', error.message || '작품을 불러오지 못했습니다.'));
        return;
      }
      if (mine !== detailToken || destroyed || state.stage !== 'view') return;
      stageHost.replaceChildren();
      const shell = el('div', null, {className:'showcase-viewer'});
      const main = el('div', null, {className:'showcase-viewer-main'});
      const side = el('aside', null, {className:'showcase-viewer-label'});
      const author = detail.author_label || detail.student_name || '학생';
      side.append(el('h2', detail.title, {className:'showcase-viewer-title'}), el('p', '작성: ' + author, {className:'utility-help showcase-item-by'}));
      if (teacher) side.append(itemStatusBadge(detail.status || 'draft'));
      if (state.exhibition && state.exhibition.description) side.append(el('p', state.exhibition.description, {className:'utility-help'}));
      if (detail.teacher_note) side.append(el('div', `선생님 말씀: ${detail.teacher_note}`, {className:'showcase-item-note'}));
      if (detail.content_text) main.append(el('div', detail.content_text, {className:'showcase-detail-body' + (teacher ? '' : ' student')}));
      if (safeList(detail.media).length) main.append(renderMediaGallery(el('div', null, {className:'showcase-film'}), {classId:cId, showcaseId:item.id}, detail.media));
      const nav = el('div', null, {className:'showcase-viewer-nav'});
      const prev = button('이전 작품', () => step(-1), true);
      const nextButton = button('다음 작품', () => step(1), true);
      prev.disabled = index === 0;
      nextButton.disabled = index === state.items.length - 1;
      nav.append(prev, el('span', (index + 1) + ' / ' + state.items.length, {className:'showcase-viewer-count'}), nextButton);
      side.append(nav);
      shell.append(main, side);
      stageHost.append(shell);
      // Swipe: horizontal travel of 40px or more, and more horizontal than vertical.
      let start = null;
      main.addEventListener('pointerdown', event => { start = {x:event.clientX, y:event.clientY}; });
      main.addEventListener('pointerup', event => {
        if (!start) return;
        const dx = event.clientX - start.x, dy = event.clientY - start.y;
        start = null;
        if (Math.abs(dx) >= 40 && Math.abs(dx) > Math.abs(dy)) step(dx < 0 ? 1 : -1);
      });
      main.addEventListener('pointercancel', () => { start = null; });
      const comments = el('section', null, {className:'showcase-viewer-comments'});
      if (teacher) renderTeacherComments(comments, detail, cId, item.id);
      else renderStudentComments(comments, detail, cId, item.id);
      stageHost.append(comments);
    }

    return {
      start:() => toWheel(),
      destroy() {
        destroyed = true;
        cancelFx();
        releaseWheel();
        document.removeEventListener('keydown', onKey);
        host.remove();
      }
    };
  }

  // ------------------------------------------------------------------ Teacher
  async function renderTeacher(root) {
    const rooms = activeClasses();
    if (!rooms.length) {
      section(root, '학급이 없습니다', '학급을 먼저 만들고 학생을 등록해 주세요.');
      return null;
    }
    if (!classId || !rooms.some(room => room.id === classId)) {
      empty(root, '위쪽에서 학급을 골라 주세요.');
      return null;
    }
    const room = rooms.find(item => item.id === classId);
    note(root, '전시 및 댓글 원칙: 교사가 선정한 작품만 해당 학급에 공개되며, 학생 댓글은 교사의 사전 승인을 거친 뒤 게시됩니다. 외부 공개, 좋아요, 인기순위 경쟁은 일체 지원하지 않습니다.');
    const app = createExhibitionApp({root:section(root, '학급 전시실'), teacher:true, classId, className:room && room.name});
    await app.start();
    return app;
  }

  // ------------------------------------------------------------------ Student
  async function renderStudent(root) {
    const rooms = safeList(await api('memberships'));
    let current = null;
    let selected = rooms[0]?.id || '';

    const header = section(root, '우리 반 작품 전시실', '선생님이 공개해 주신 우리 반 친구들의 멋진 작품을 감상하고 격려의 댓글을 남겨보세요.');
    const classPicker = el('select', null, {name:'showcaseClass'});
    rooms.forEach(room => option(classPicker, room.id, room.name || '학급'));
    header.append(labelled('학급 선택', classPicker));
    note(root, '따뜻한 배움 공간: 내가 남긴 댓글은 선생님의 확인(승인)을 거친 후에 우리 반 친구들에게 보입니다. 타인을 비난하거나 상처 주는 말은 삼가주세요.');
    const holder = section(root, '전시회');

    async function load() {
      if (current) { current.destroy(); current = null; }
      if (!selected) {
        holder.append(el('p', '소속된 학급 정보를 확인할 수 없습니다.'));
        return;
      }
      const room = rooms.find(item => item.id === selected);
      current = createExhibitionApp({root:holder, teacher:false, classId:selected, className:room && room.name});
      await current.start();
    }
    classPicker.onchange = () => { selected = classPicker.value; load().catch(showError); };
    await load();
    return {destroy() { if (current) { current.destroy(); current = null; } }};
  }
})();
