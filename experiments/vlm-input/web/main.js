// 주소(#)를 보고 화면을 바꾼다. #(목록), #capture(분석 시작), #t/이름/탭(결과)
import list from '/web/list.js';
import capture from '/web/capture.js';
import result from '/web/result.js';

const app = document.getElementById('app');
let now = null, shown = '';

async function show() {
  const want = location.hash.slice(1), [page, name = '', tab = ''] = want.split('/');
  if (want === shown && now) return;
  if (now?.mayLeave && !await now.mayLeave(want)) {
    history.replaceState(null, '', '#' + shown);
    return;
  }
  if (page === 't' && now?.move?.(decode(name), tab)) { shown = want; return; }  // 같은 결과 안에서는 탭만 바꾼다
  now?.close?.();
  shown = want;
  app.replaceChildren();
  app.className = page || 'list';
  now = page === 'capture' ? capture(app) : page === 't' ? result(app, decode(name), tab) : list(app);
  scrollTo(0, 0);
}
function decode(name) { try { return decodeURIComponent(name); } catch { return name; } }

addEventListener('hashchange', show);
show();
