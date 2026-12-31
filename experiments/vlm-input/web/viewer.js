// 시청자 화면: 공유한 화면과 소리를 정한 만큼 늦춰 틀고, 그사이 만들어진 해설을 제자리에 얹는다.
// 시각은 모두 분석이 시작된 뒤로 흐른 초다. 분석 결과의 시각과 같다.
import { badge, enc, fine, fineRange, make, PUT, set } from '/web/common.js';

/** 화면을 늦춰 그리는 워커 코드. capture.js의 워커 앞에 붙는다. 그림을 압축해 두었다가 제때 풀어 그린다(20초에 15MB쯤).
 * 창 크기가 바뀌어도 압축기를 다시 켜지 않게, 녹화(record.py)처럼 처음 크기의 판 안에 비율대로 넣는다. */
export const LATE = `
const clockNow = () => performance.timeOrigin + performance.now();
async function viewer(canvas, delay) {
  const pen = canvas.getContext('2d'), line = [], ready = [];
  let sheet = null, ink = null, config = null, encoder = null, decoder = null, count = 0, stopped = false, shown = false, over = false, broken = 0;
  const pick = async (width, height) => {
    const base = { width, height, bitrate: 6e6, framerate: 30, latencyMode: 'realtime' };
    for (const more of [{ codec: 'avc1.640032', avc: { format: 'avc' }, hardwareAcceleration: 'prefer-hardware' }, { codec: 'avc1.640032', avc: { format: 'avc' } }, { codec: 'vp8' }])
      try { if ((await VideoEncoder.isConfigSupported({ ...base, ...more })).supported) return { ...base, ...more }; } catch { }
    throw Error('이 브라우저에서는 시청자 화면을 만들 수 없습니다.');
  };
  const fail = why => { encoder = null; if (over) return; if (++broken < 4) return void start(); over = true; postMessage({ dark: why.message }); };
  const open = () => { decoder = new VideoDecoder({ output: f => ready.push(f), error: () => { decoder = null; } }); };
  function turn() {
    if (over) return;
    const t = clockNow() - delay;
    while (line.length && line[0].chunk.timestamp / 1000 < t + 250 && (decoder?.decodeQueueSize ?? 0) < 8 && ready.length < 10) {
      const { chunk, setup } = line[0];
      if (!decoder || decoder.state === 'closed') { if (chunk.type !== 'key') { line.shift(); continue; } open(); decoder.configure({ ...line[0].last, optimizeForLatency: true }); }
      else if (setup) decoder.configure({ ...setup, optimizeForLatency: true });
      line.shift(); decoder.decode(chunk);
      if (stopped && !line.length) decoder.flush().catch(() => { });
    }
    let due = null;
    while (ready.length && ready[0].timestamp / 1000 <= t) { due?.close(); due = ready.shift(); }
    if (due) {
      if (canvas.width !== due.displayWidth || canvas.height !== due.displayHeight) { canvas.width = due.displayWidth; canvas.height = due.displayHeight; }
      pen.drawImage(due, 0, 0); due.close();
      if (!shown) { shown = true; postMessage({ shown: true }); }
    }
    setTimeout(turn, 8);
  }
  turn();
  async function start() {
    try {
      const setup = await pick(sheet.width, sheet.height);
      const mine = encoder = new VideoEncoder({ error: why => { if (mine === encoder) fail(why); }, output: (chunk, meta) => { broken = 0; if (meta?.decoderConfig) config = meta.decoderConfig; line.push({ chunk, setup: meta?.decoderConfig, last: config }); } });
      mine.configure(setup); count = 0;
    } catch (why) { fail(why); }
  }
  return {
    ready: () => !!config || over,
    /** source가 없으면 화면이 멈춰 있는 것이다. 앞 그림을 한 번 더 넣는다. */
    add(at, source) {
      if (over || stopped) return;
      if (source) {
        const w = source.displayWidth, h = source.displayHeight;
        if (!sheet) {
          const scale = Math.min(1, 1920 / w);
          sheet = new OffscreenCanvas(Math.max(2, Math.round(w * scale / 2) * 2), Math.max(2, Math.round(h * scale / 2) * 2)); ink = sheet.getContext('2d', { alpha: false }); start();
        }
        const size = Math.min(sheet.width / w, sheet.height / h), x = Math.round((sheet.width - w * size) / 2), y = Math.round((sheet.height - h * size) / 2);
        if (x > 0 || y > 0) ink.fillRect(0, 0, sheet.width, sheet.height);
        ink.drawImage(source, x, y, sheet.width - 2 * x, sheet.height - 2 * y);
      }
      if (!sheet || encoder?.state !== 'configured' || encoder.encodeQueueSize > 4) return;
      const frame = new VideoFrame(sheet, { timestamp: Math.round(at * 1000), alpha: 'discard' });
      try { encoder.encode(frame, { keyFrame: count++ % 60 === 0 }); } catch (why) { fail(why); } finally { frame.close(); }
    },
    async stop() { stopped = true; try { if (encoder?.state === 'configured') await encoder.flush(); } catch { } },
  };
}
`;
const DELAYS = [15, 20, 25, 30, 45];  // 15초를 모은 뒤 남는 만큼이 답과 목소리를 만드는 시간이다
export const delays = () => { const one = make('select'); one.append(...DELAYS.map(n => new Option(`${n}초 늦춤${n < 25 ? " (해설이 빠질 수 있음)" : ""}`, n))); one.value = 30; return one; };
export const able = () => 'VideoEncoder' in window && 'VideoDecoder' in window && 'transferControlToOffscreen' in HTMLCanvasElement.prototype;

/** screen: 화면이 들어갈 자리. track: 공유한 소리(없을 수 있음). alone: 나레이션이 다시 공유되지 않는지 */
export default function viewer(screen, { name, delay, mix, track, alone, tab }) {
  const canvas = make('canvas', 'late'), wait = make('div', 'wait', null, make('strong'), make('span', '', '나레이션을 만들 시간만큼 늦춰서, 시청자가 보게 될 화면과 나레이션을 함께 보여 줍니다.'));
  const said = make('p', 'said'), when = make('strong', 'live'), heard = make('input'), told = make('input'), note = make('p', 'muted'), list = make('ul', 'lines');
  const box = make('section', 'viewer', null, make('div', 'line', null, when, make('label', 'radio', null, heard, '원본 소리'), make('label', 'radio', null, told, '나레이션')), note, list);
  heard.type = told.type = 'checkbox'; said.hidden = true;
  screen.append(canvas, wait, said);
  const paper = canvas.transferControlToOffscreen();
  const sound = new AudioContext(), voice = sound.createGain(), duck = sound.createGain(), original = sound.createGain();
  voice.connect(sound.destination); duck.connect(original).connect(sound.destination);
  if (track) { const late = sound.createDelay(delay + 1); late.delayTime.value = delay; sound.createMediaStreamSource(new MediaStream([track])).connect(late).connect(duck); }
  sound.resume();
  // 탭이 아닌 화면을 공유하면 원래 소리가 스피커로 바로 나온다. 늦춘 소리까지 틀면 두 번 들린다
  heard.checked = !!track && tab && alone; heard.disabled = !track || !alone; told.checked = alone; told.disabled = !alone;
  set(note, !alone ? '지금처럼 공유하면 여기서 튼 나레이션이 다시 분석에 들어가서, 소리는 끄고 글로만 보여 줍니다. 크롬 탭을 골라 공유하면 함께 들을 수 있습니다.'
    : track && !tab ? '공유한 창의 소리가 스피커로 먼저 나오므로 늦춘 원본 소리는 꺼 두었습니다. 크롬 탭을 골라 공유하면 화면, 원본 소리, 나레이션이 모두 맞게 들립니다.' : '');
  note.hidden = !note.textContent;
  const loud = () => { said.role = told.checked ? null : 'status'; original.gain.value = heard.checked ? 1 : 0; voice.gain.value = told.checked ? 1 : 0; };
  heard.onchange = told.onchange = loud; loud();

  let queue = Promise.resolve(), began = 0, shown = false, end = Infinity, over = false, making = true, spans = [], rows = [], done = () => { };
  const id = row => `${row.n}-${row.k ?? 1}`;  // 한 묶음에 해설이 여럿일 수 있다
  const known = new Map(), now = () => performance.timeOrigin + performance.now(), at = () => (now() - began) / 1000 - delay;
  const timer = setInterval(() => {
    if (!began || over) return;
    const t = at(), left = Math.ceil(-t);
    wait.hidden = shown && t >= 0;
    if (!wait.hidden) set(wait.firstChild, left > 0 ? `시청자 화면까지 ${left}초` : '시청자 화면을 여는 중입니다.');
    set(when, t < 0 ? '시청자 화면을 기다리는 중' : `시청자 화면 ${fine(Math.min(t, end))}${end < Infinity ? ` / ${fine(end)}` : ` (방송보다 ${delay}초 늦음)`}`);
    const one = rows.find(r => r.state === 'placed' && t >= r.start && t < r.end + .3);
    said.hidden = !one; if (one) set(said, one.text);
    for (const [key, li] of known) li.classList.toggle('on', !!one && id(one) === key);
    if (t > Math.max(end, ...rows.map(r => r.state === 'placed' ? r.end : 0)) + .4 && (!making || t > end + 60)) done();  // 끝에 걸친 해설과 아직 만드는 해설까지 들려준다
  }, 100);

  async function place(row) {
    const answer = await fetch(`/out/${enc(name)}/voice/${enc(row.file)}`), clip = await sound.decodeAudioData(await answer.arrayBuffer());
    if (over) return;
    const start = sound.currentTime + (began + (row.start + delay) * 1000 - now()) / 1000, late = Math.max(0, sound.currentTime - start);
    if (late >= clip.duration) return;
    const one = sound.createBufferSource(), g = duck.gain, clock = sound.currentTime;
    one.buffer = clip; one.connect(voice); one.start(Math.max(start, clock), late);
    // 늦게 온 해설이 먼저 온 것보다 앞에 놓일 수 있어, 남은 것 모두로 다시 예약한다
    spans = [...spans, [start, start + clip.duration]].filter(([, b]) => b + mix.after > clock);
    const level = x => Math.min(1, ...spans.map(([a, b]) => x <= a - mix.before || x >= b + mix.after ? 1 : x < a ? 1 - (1 - mix.duck) * (x - a + mix.before) / mix.before : x > b ? mix.duck + (1 - mix.duck) * (x - b) / mix.after : mix.duck));
    g.cancelScheduledValues(0); g.setValueAtTime(level(clock), clock);
    for (const x of spans.flatMap(([a, b]) => [a - mix.before, a, b, b + mix.after]).filter(x => x > clock).sort((a, b) => a - b)) g.linearRampToValueAtTime(level(x), x);
  }
  return {
    box, paper,
    /** 분석이 첫 그림을 받은 때. 시청자 화면은 이때부터 delay초 뒤에 시작한다. */
    begin(t) { began = t; },
    /** 서버가 해설을 다 만들었다. */
    made() { making = false; },
    show() { shown = true; },
    /** 새로 만들어진 해설. 이미 본 것은 넘긴다. */
    add(some) {
      for (const row of some ?? []) if (!known.has(id(row)) && began) {
        const li = make('li', '', null, make('span', 'when', row.start == null ? fine(row.want ?? row.slots[0]?.start ?? 0) : fineRange(row.start, row.end)), make('span', '', row.text), badge(...PUT[row.state]), row.why ? make('span', 'muted', row.behind ? `${row.why} (${row.behind.toFixed(1)}초 늦음)` : row.why) : '');
        known.set(id(row), li); rows.push(row); list.prepend(li);
        if (row.state === 'placed') queue = queue.then(() => place(row)).catch(() => { li.append(make('span', 'bad', '목소리를 읽지 못했습니다.')); });
      }
    },
    /** 입력이 끝났다. 늦춰 둔 나머지를 다 틀면 after를 부른다. */
    finish(after) { end = began ? (now() - began) / 1000 : 0; done = () => { done = () => { }; after(); }; if (!began) done(); },
    left: () => Math.max(0, Math.ceil(end - at())),
    close() { over = true; clearInterval(timer); sound.close(); for (const x of [canvas, wait, said, box]) x.remove(); },
  };
}
