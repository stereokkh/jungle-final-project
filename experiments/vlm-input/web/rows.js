// 시간순 목록. 글자가 수천 줄이어도 보이는 줄만 만든다
import { make } from '/web/common.js';

const TALL = 60, SPARE = 6;

/** draw(row, i) → 줄에 넣을 것들, pick(i) → 눌렀을 때 */
export default function rows(draw, pick) {
  const box = make('div', 'rows'), inner = make('div'), made = new Map();
  let all = [], active = new Set(), chosen = -1, touched = 0;
  box.tabIndex = 0; box.setAttribute('role', 'listbox'); box.append(inner); inner.setAttribute('role', 'presentation');

  function paint() {
    const from = Math.max(0, Math.floor(box.scrollTop / TALL) - SPARE), to = Math.min(all.length, Math.ceil((box.scrollTop + box.clientHeight) / TALL) + SPARE);
    for (const [i, one] of made) if (i < from || i >= to) { one.remove(); made.delete(i); }
    for (let i = from; i < to; i++) {
      if (made.has(i)) continue;
      const one = make('div', 'row', null, ...draw(all[i], i));
      one.id = `row${i}`; one.dataset.i = i; one.style.top = `${i * TALL}px`; one.setAttribute('role', 'option');
      made.set(i, one); inner.append(one); mark(i);
    }
  }
  function mark(i) {
    const one = made.get(i);
    if (!one) return;
    one.classList.toggle('now', active.has(i)); one.classList.toggle('on', i === chosen); one.setAttribute('aria-selected', i === chosen);
  }
  const browsing = () => performance.now() - touched < 4000;
  function reach(i) {
    const top = i * TALL;
    if (top < box.scrollTop) box.scrollTop = top - TALL / 2;
    else if (top + TALL > box.scrollTop + box.clientHeight) box.scrollTop = top + TALL * 1.5 - box.clientHeight;
  }
  box.addEventListener('scroll', paint, { passive: true });
  for (const act of ['wheel', 'touchmove', 'pointerdown']) box.addEventListener(act, () => { touched = performance.now(); }, { passive: true });
  inner.onclick = e => { const one = e.target.closest('.row'); if (one && !e.target.closest('button')) pick(+one.dataset.i); };
  box.onkeydown = e => {
    if (e.target !== box) return;
    const step = { ArrowDown: 1, ArrowUp: -1, PageDown: 8, PageUp: -8, Home: -1e9, End: 1e9 }[e.key];
    if (!step || !all.length) return;
    e.preventDefault(); pick(Math.min(Math.max(chosen + step, 0), all.length - 1));
  };
  const sizer = new ResizeObserver(paint); sizer.observe(box);
  return {
    box,
    /** keep: 넘겨 보던 자리를 그대로 둔다 */
    fill(list, keep) { const top = keep ? box.scrollTop : 0; all = list; active = new Set(); chosen = -1; inner.style.height = `${all.length * TALL}px`; for (const one of made.values()) one.remove(); made.clear(); box.scrollTop = top; paint(); },
    /** 지금 시각에 걸친 줄을 밝힌다. 사용자가 목록을 넘겨 보는 중이면 따라가지 않는다. */
    light(list, follow) {
      const before = active; active = new Set(list);
      for (const i of new Set([...before, ...active])) if (before.has(i) !== active.has(i)) mark(i);
      if (follow && list.length && !before.has(list.at(-1)) && !browsing()) reach(list.at(-1));
    },
    /** follow: 사용자가 누른 것이 아니라 재생을 따라간 것 */
    choose(i, follow) { const old = chosen; chosen = i; mark(old); mark(i); if (i >= 0) { if (!follow || !browsing()) reach(i); box.setAttribute('aria-activedescendant', `row${i}`); } },
    close() { sizer.disconnect(); },
  };
}
