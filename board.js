'use strict';

const board = document.getElementById('board');
const instagram = location.pathname === '/board/instagram';
if (instagram) {
  board.dataset.metric = 'followers';
  board.setAttribute('aria-label', 'Instagram 追蹤人數');
}
const view = CounterframeView.mount(board);
view.digits.id = 'digits';

let naturalSize;
function fitOutput() {
  const width = naturalSize?.inlineSize || board.offsetWidth;
  const height = naturalSize?.blockSize || board.offsetHeight;
  if (!width || !height) return;
  const limit = board.dataset.fit === 'contain' ? Infinity : 1;
  board.style.setProperty('--output-scale', Math.min(limit, innerWidth / width, innerHeight / height));
}
// Measure the unscaled border box, including late-loading fonts and channel icons.
new ResizeObserver(([entry]) => {
  naturalSize = entry.borderBoxSize?.[0] || entry.borderBoxSize;
  fitOutput();
}).observe(board, {box:'border-box'});
window.addEventListener('resize', fitOutput);

function hide() {
  board.hidden = true;
  view.clear();
}

async function refresh() {
  const request = new AbortController();
  const timeout = setTimeout(() => request.abort(), 3000);
  try {
    const response = await fetch(instagram ? '/api/output/instagram' : '/api/output', { cache: 'no-store', signal: request.signal });
    if (!response.ok) throw Error();
    const { active, count, style, fontFace, titleFontFace } = await response.json();
    if (active !== true || typeof count !== 'string' || !/^\d{1,32}$/.test(count)) {
      hide();
    } else {
      board.hidden = false;
      view.paint(style || {}, fontFace, titleFontFace);
      view.showCount(BigInt(count));
      const mode = style?.fitMode === 'contain' ? 'contain' : 'shrink';
      if (board.dataset.fit !== mode) {
        board.dataset.fit = mode;
        fitOutput();
      }
    }
  } catch { hide(); }
  finally {
    clearTimeout(timeout);
    setTimeout(refresh, 1000);
  }
}
refresh();
