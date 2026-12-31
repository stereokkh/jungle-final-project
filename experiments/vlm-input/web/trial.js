// 빠진 해설을 영상에 넣어 볼 자리. 결과 파일은 바꾸지 않고 브라우저에서만 넣어 본다
const REST = .5;  // 앞뒤 해설과 띄우는 시간(onair.py와 같음)

/** 목소리가 있는데 넣지 못한 해설 */
export const spare = r => ['late', 'long', 'overlap'].includes(r.state) && !!r.file && r.length > 0;

/** 켠 해설마다 {start, end, over, past}를 고른다. over: 다른 해설과 겹치는 초, past: 조용한 자리를 넘기는 초.
 *  다른 해설과 덜 겹치는 곳, 자리를 덜 넘기는 곳, 말하려던 시각(want)과 가까운 곳, 더 긴 자리, 더 앞의 순서로 고른다. */
export function places(rows, on, duration = Infinity) {
  const clash = (start, end, others) => others.reduce((n, [a, b]) => n + Math.max(0, Math.min(end, b) - Math.max(start, a)), 0);
  const busy = rows.filter(r => r.state === 'placed' && r.start != null).map(r => [r.start, r.end]), got = new Map();
  for (const r of rows.filter(r => on.has(r) && spare(r)).sort((a, b) => a.at - b.at)) {
    const slots = r.slots?.length ? r.slots : [{ start: r.at, end: r.at }], tries = [];
    for (const s of slots) for (const start of [s.start, ...r.want >= s.start && r.want < s.end ? [r.want, Math.max(s.start, Math.min(r.want, s.end - r.length))] : [], ...busy.filter(([a, b]) => a < s.end && b + REST > s.start && b + REST < duration).map(b => b[1] + REST)]) {
      const end = start + r.length;
      tries.push({ start, end, over: clash(start, end, busy), past: Math.max(0, end - s.end), room: s.end - s.start });
    }
    const less = (a, b) => Math.abs(a - b) < .05 ? 0 : a - b;
    const best = tries.sort((a, b) => less(a.over, b.over) || less(a.past, b.past) || (r.want == null ? 0 : Math.abs(a.start - r.want) - Math.abs(b.start - r.want)) || b.room - a.room || a.start - b.start)[0];
    got.set(r, best); busy.push(best.span = [best.start, best.end]);
  }
  for (const x of got.values()) x.over = clash(x.start, x.end, busy.filter(b => b !== x.span));  // 나중에 넣은 것과 겹치는 것까지
  return got;
}
