// 아래의 시간 줄. 누르거나 끌면 그 시각으로 간다. 항목이 수천 개여도 느려지지 않게 캔버스에 그린다
import { clock, fine, make } from '/web/common.js';

const TALL = 22, AXIS = 20;

export default function timeline(duration, seek) {
  const names = make('div', 'lanes'), pad = make('canvas'), head = make('i', 'head'), tip = make('span', 'tip'), line = make('div', 'track', null, pad, head, tip);
  const box = make('div', 'timeline', null, names, line);
  let lanes = [], now = 0, wide = 0;
  Object.assign(line, { tabIndex: 0 }); line.setAttribute('role', 'slider'); line.setAttribute('aria-label', '재생 위치'); line.setAttribute('aria-valuemin', 0); line.setAttribute('aria-valuemax', Math.round(duration));
  tip.hidden = true;

  function paint() {
    wide = line.clientWidth;
    if (!wide) return;
    const high = AXIS + lanes.length * TALL, dpr = devicePixelRatio || 1;
    pad.width = Math.round(wide * dpr); pad.height = Math.round(high * dpr); pad.style.height = line.style.height = `${high}px`;
    const pen = pad.getContext('2d'), at = t => t / duration * wide;
    pen.scale(dpr, dpr); pen.font = '12px "Malgun Gothic", sans-serif'; pen.textBaseline = 'middle';
    const gap = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600].find(g => at(g) >= 64) ?? 7200;
    for (let t = 0; t <= duration; t += gap) {
      pen.fillStyle = '#2f343c'; pen.fillRect(at(t), AXIS - 5, 1, high);
      pen.fillStyle = '#a9afb8'; if (at(t) + 40 < wide) pen.fillText(clock(t), at(t) + 4, AXIS / 2);
    }
    lanes.forEach((lane, i) => {
      const top = AXIS + i * TALL;
      pen.fillStyle = '#2f343c'; pen.fillRect(0, top, wide, 1);
      for (const x of lane.items) {
        const color = x.color ?? lane.color;
        if (x.end == null) { pen.fillStyle = color; pen.fillRect(at(x.start) - 1, top + 4, 3, TALL - 7); continue; }
        const left = at(x.start), size = Math.max(2, at(x.end) - left - 1);
        pen.fillStyle = color; pen.globalAlpha = x.faint ? .3 : .85; pen.fillRect(left, top + 4, size, TALL - 7); pen.globalAlpha = 1;
        if (x.label && size > 26) { pen.fillStyle = '#111'; pen.save(); pen.beginPath(); pen.rect(left, top, size, TALL); pen.clip(); pen.fillText(x.label, left + 5, top + TALL / 2 + 1); pen.restore(); }
      }
    });
    place();
  }
  const place = () => { head.style.transform = `translateX(${now / duration * wide}px)`; };
  const time = e => { const area = line.getBoundingClientRect(); return Math.min(Math.max((e.clientX - area.left) / area.width, 0), 1) * duration; };
  line.onpointerdown = e => { if (e.button) return; line.setPointerCapture(e.pointerId); seek(time(e)); };
  line.onpointermove = e => {
    const t = time(e);
    tip.hidden = false; tip.textContent = fine(t); tip.style.left = `${Math.min(Math.max(t / duration * wide, 24), wide - 24)}px`;
    if (e.buttons & 1 && line.hasPointerCapture(e.pointerId)) seek(t);
  };
  line.onpointerleave = () => { tip.hidden = true; };
  line.onkeydown = e => {
    const to = { ArrowLeft: now - 1, ArrowRight: now + 1, PageUp: now - 10, PageDown: now + 10, Home: 0, End: duration }[e.key];
    if (to !== undefined) { e.preventDefault(); seek(Math.min(Math.max(to, 0), duration)); }
  };
  const sizer = new ResizeObserver(() => { if (line.clientWidth !== wide) paint(); }); sizer.observe(line);
  return {
    box,
    fill(list) {
      lanes = list;
      names.replaceChildren(...lanes.map(lane => { const one = make('div', '', lane.name); one.title = lane.name; one.style.setProperty('--c', lane.color); return one; }));
      paint();
    },
    move(t) { now = t; place(); line.setAttribute('aria-valuenow', Math.round(t)); line.setAttribute('aria-valuetext', clock(t)); },
    close() { sizer.disconnect(); },
  };
}
