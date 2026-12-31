// 묶음 하나의 프레임을 가로로 늘어놓는다. 누르면 그 시각으로, 좌우로 끌면 이어서 넘겨 본다
import { areaColor, BASE, fine, make, OBJECT } from '/web/common.js';

const CAME = { passed: '건너뛴 묶음에서 넘어온 프레임', again: '앞 묶음에서 다시 보낸 프레임' };

export default function strip(meta, address, seek, hold) {
  const box = make('div', 'strip');
  let frames = [], cards = [], lit = -1, drag = null;

  function card(f) {
    const color = f.kind === 'base' ? BASE : f.kind === 'roi' ? areaColor(meta.custom, 'pixel', f.areas[0]) : OBJECT;
    const kind = f.kind === 'base' ? `${meta.every}초 간격 기본 프레임` : f.kind === 'roi' ? `ROI 변화 · ${f.areas.join(', ')}` : '객체 탐지';
    const image = make('img'); Object.assign(image, { alt: `${fine(f.t)} 프레임`, loading: 'lazy', decoding: 'async', draggable: false, src: address(f.file) });
    image.onerror = () => { image.replaceWith(make('div', 'missing', '그림 파일이 없습니다')); };
    const reason = [...f.why.map(w => w.what), CAME[f.came]].filter(Boolean).join(' · ') || `${meta.every}초마다 뽑음`;
    // 기본 프레임과 같은 때에 바뀌었거나 여러 칸이 함께 바뀌었으면 테두리 하나로는 알 수 없다
    const also = f.areas.slice(f.kind === 'roi' ? 1 : 0).map(a => { const chip = make('b', '', a); chip.style.setProperty('--c', areaColor(meta.custom, 'pixel', a)); return chip; });
    const one = make('figure', `frame ${f.kind}`, null, image, also.length ? make('div', 'chips', null, ...also) : null, make('figcaption', '', null, make('strong', '', fine(f.t)), make('span', 'kind', kind), make('span', 'muted', reason)));
    one.style.setProperty('--c', color); one.title = `${fine(f.t)}\n${kind}\n${reason}`;
    return one;
  }
  const middle = c => c.offsetLeft + c.offsetWidth / 2;
  /** 카드의 가운데가 그 프레임의 시각이고, 카드 사이는 두 시각 사이다. */
  function time(x) {
    const at = x - box.getBoundingClientRect().left + box.scrollLeft;
    let i = cards.findIndex(c => middle(c) > at);
    if (i === 0) return frames[0].t;
    if (i < 0) return frames.at(-1).t;
    const a = middle(cards[i - 1]), b = middle(cards[i]);
    return frames[i - 1].t + (frames[i].t - frames[i - 1].t) * (at - a) / (b - a);
  }
  box.onpointerdown = e => {
    const one = e.target.closest('.frame');
    if (e.button || !one) return;  // 스크롤 막대는 그대로 쓴다
    e.preventDefault(); box.focus({ preventScroll: true }); box.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, from: e.clientX, i: cards.indexOf(one), moved: false };
    hold(true); requestAnimationFrame(pull);
  };
  box.onpointermove = e => {
    if (!drag) return;
    drag.x = e.clientX;
    if (Math.abs(drag.x - drag.from) > 4) drag.moved = true;
    if (drag.moved) { box.classList.add('drag'); seek(time(drag.x)); }
  };
  box.onpointerup = box.onpointercancel = e => {
    if (!drag) return;
    if (!drag.moved && e.type === 'pointerup') pick(drag.i);
    drag = null; box.classList.remove('drag'); hold(false);
  };
  /** 끝까지 끌면 목록도 따라 넘어간다. */
  function pull() {
    if (!drag) return;
    const area = box.getBoundingClientRect(), near = 60;
    const push = drag.x < area.left + near ? drag.x - area.left - near : drag.x > area.right - near ? drag.x - area.right + near : 0;
    if (drag.moved && push) { const before = box.scrollLeft; box.scrollLeft += Math.max(-24, Math.min(24, push / 4)); if (box.scrollLeft !== before) seek(time(drag.x)); }
    requestAnimationFrame(pull);
  }
  // 프레임 시각에 딱 맞추면 바로 앞 그림이 보일 수 있어 아주 조금 뒤로 간다
  const pick = i => { if (frames[i]) seek(frames[i].t + .005); };
  box.tabIndex = 0; box.setAttribute('role', 'group'); box.setAttribute('aria-label', '이 묶음의 프레임. 좌우 방향키로 옮깁니다');
  box.onkeydown = e => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (step) { e.preventDefault(); pick(Math.min(Math.max(lit + step, 0), frames.length - 1)); }
  };
  return {
    box,
    fill(list) { frames = list; lit = -1; cards = frames.map(card); box.replaceChildren(...cards); box.scrollLeft = 0; },
    move(t) {
      const i = frames.findLastIndex(f => f.t <= t + .02);
      if (i === lit) return;
      cards[lit]?.classList.remove('now'); cards[i]?.classList.add('now'); lit = i;
      if (drag || i < 0) return;
      const c = cards[i];
      if (c.offsetLeft < box.scrollLeft || c.offsetLeft + c.offsetWidth > box.scrollLeft + box.clientWidth) box.scrollLeft = middle(c) - box.clientWidth / 2;
    },
  };
}
