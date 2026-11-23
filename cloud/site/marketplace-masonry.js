'use strict';
/* Marketplace masonry (MKMAIN): puts poster cards into columns, each card into the shortest column.
   No library and no CSS "columns": the cards stay in the container in sort order (Tab order and reading
   order are the sort order) and only their position is set, in pixels, from the poster ratio, so the
   places are known before any picture arrives and a late picture never moves a card.
   The pure parts (columnsFor, assign) are also exported for Node tests. */
(function (root) {
  const DEFAULT_EXTRA = 0.45; // fixed text block of a card, in units of the column width (planning only)

  /* Column count for a container width in CSS px: phone 2, tablet 3, desktop 4. */
  function columnsFor(width) {
    const w = Number(width);
    if (!(w > 0)) return 2;
    if (w >= 1024) return 4;
    if (w >= 701) return 3;
    return 2;
  }

  /* Cards in sort order, each into the shortest column (the left one on a tie). ratios[i] is the height of
     card i's poster over its width. prevHeights are the column heights already filled (cards placed before);
     the returned heights include the new cards, so a later "more" call only appends. */
  function assign(ratios, columnCount, prevHeights, extra) {
    const count = Math.max(Math.floor(Number(columnCount)) || 1, 1);
    const add = Number.isFinite(extra) ? extra : DEFAULT_EXTRA;
    const heights = [];
    for (let i = 0; i < count; i += 1) {
      const known = prevHeights && Number(prevHeights[i]);
      heights.push(known > 0 ? known : 0);
    }
    const columns = [];
    for (const raw of ratios || []) {
      const ratio = Number(raw) > 0 ? Number(raw) : 4 / 3;
      let best = 0;
      for (let c = 1; c < count; c += 1) if (heights[c] < heights[best]) best = c;
      columns.push(best);
      heights[best] += ratio + add;
    }
    return { columns, heights };
  }

  const states = typeof WeakMap === 'function' ? new WeakMap() : null;

  /* DOM side. The card's poster ratio (height / width) is read from card.dataset.mkRatio.
     Only the cards that are not placed yet are assigned; the placed ones keep their column and top.
     A new column count places every card again; a new width only recalculates the pixel positions. */
  function place(container, cards, columnCount, options) {
    const opts = options || {};
    const textPx = opts.textPx > 0 ? opts.textPx : 112;
    const gap = opts.gap >= 0 ? opts.gap : 16;
    const width = Math.max(opts.width || container.clientWidth || 0, 1);
    const count = Math.max(Math.floor(Number(columnCount)) || 1, 1);
    let st = states.get(container);
    if (!st || st.count !== count || cards.length < st.cards.length || (st.cards[0] && st.cards[0] !== cards[0])) {
      st = { count, cards: [], heights: new Array(count).fill(0), colRatio: new Array(count).fill(0),
        colCards: new Array(count).fill(0), slots: [] };
      states.set(container, st);
    }
    const colWidth = (width - gap * (count - 1)) / count;
    const extra = (textPx + gap) / Math.max(colWidth, 1);
    const fresh = cards.slice(st.cards.length);
    const ratios = fresh.map(card => Number(card.dataset && card.dataset.mkRatio) || 4 / 3);
    const result = assign(ratios, count, st.heights, extra);
    fresh.forEach((card, i) => {
      const col = result.columns[i];
      st.slots.push({ col, ratioAbove: st.colRatio[col], cardsAbove: st.colCards[col], ratio: ratios[i] });
      st.colRatio[col] += ratios[i];
      st.colCards[col] += 1;
      st.cards.push(card);
    });
    st.heights = result.heights;
    layout(container, st, width, textPx, gap);
    return { columns: st.slots.map(slot => slot.col), count };
  }

  /* Pixel positions from the stored slots: no assignment changes here. */
  function layout(container, st, width, textPx, gap) {
    const colWidth = (width - gap * (st.count - 1)) / st.count;
    let tallest = 0;
    st.cards.forEach((card, i) => {
      const slot = st.slots[i];
      const top = slot.ratioAbove * colWidth + slot.cardsAbove * (textPx + gap);
      card.style.width = colWidth + 'px';
      card.style.left = slot.col * (colWidth + gap) + 'px';
      card.style.top = top + 'px';
      const bottom = top + slot.ratio * colWidth + textPx;
      if (bottom > tallest) tallest = bottom;
    });
    container.style.height = Math.ceil(tallest) + 'px';
    container.dataset.mkCols = String(st.count);
    st.lastWidth = width;
    st.textPx = textPx;
    st.gap = gap;
  }

  /* The container got a new width with the same column count: positions only. */
  function relayout(container, width) {
    const st = states.get(container);
    if (!st) return false;
    layout(container, st, Math.max(width || container.clientWidth || 0, 1), st.textPx, st.gap);
    return true;
  }

  function reset(container) { if (states) states.delete(container); }
  function columnOf(container, card) {
    const st = states.get(container);
    const at = st ? st.cards.indexOf(card) : -1;
    return at < 0 ? -1 : st.slots[at].col;
  }

  const exported = { columnsFor, assign, place, relayout, reset, columnOf };
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
  root.MarketMasonry = exported;
})(typeof window !== 'undefined' ? window : globalThis);
