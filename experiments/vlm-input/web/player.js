// 원본 영상과 해설을 같은 시각으로 튼다. 탭을 바꿔도 이 플레이어 하나를 계속 쓴다
import { make, set } from '/web/common.js';

const AHEAD = 20, SLIP = .08;  // 이만큼 앞의 해설까지 예약하고, 영상과 이만큼 어긋나면 다시 맞춘다

/** tick(t): 재생 위치가 바뀔 때마다. address(file): 결과 파일의 주소 */
export default function player(meta, address, tick, lost) {
  const video = make('video'), still = make('img'), boxes = make('div', 'boxes marks'), note = make('p', 'muted'), screen = make('div', 'screen', null, video, still, boxes);
  const both = make('input'), choice = make('label', 'radio', null, both, '나레이션 함께 듣기'), box = make('div', 'player', null, screen, make('div', 'line', null, choice, note));
  let film = meta.video, held = false, want = null, at = 0, over = false, last = -1, pics = [];
  both.type = 'checkbox'; still.alt = ''; note.setAttribute('role', 'status');
  Object.assign(video, { controls: true, preload: 'auto', playsInline: true });
  if (film) video.src = `/video?name=${encodeURIComponent(meta.name)}`; else noFilm('원본 영상을 저장하기 전에 만든 결과입니다. 가장 가까운 프레임을 보여 줍니다.');
  video.onerror = () => { if (film) noFilm('원본 영상을 재생하지 못했습니다. 가장 가까운 프레임을 보여 줍니다.'); };
  function noFilm(words) { at = want ?? (video.currentTime || 0); want = null; film = false; choice.hidden = true; boxes.replaceChildren(); video.hidden = true; still.hidden = false; set(note, words); show(); queueMicrotask(() => lost?.()); }
  still.hidden = film;

  const now = () => film ? want ?? video.currentTime : at;
  function tell() { const t = now(); if (Math.abs(t - last) > .001) { last = t; if (!film) show(); tick(t); } }
  (function loop() { if (over) return; if (film && !video.paused) tell(); requestAnimationFrame(loop); })();

  /** 끄는 동안 수십 번 불려도 한 번에 하나씩만 옮기고, 늘 마지막 자리로 끝난다. */
  function seek(t) {
    t = Math.min(Math.max(t, 0), meta.duration);
    if (!film) { at = t; return tell(); }
    want = t; tell();
    if (!video.seeking) go();
  }
  function go() {
    const t = want, end = Number.isFinite(video.duration) ? video.duration : t;
    if (video.readyState < 1) return;  // 정보가 오면 loadedmetadata에서 옮긴다
    video.currentTime = Math.min(t, end); go.sent = t;
  }
  video.addEventListener('loadedmetadata', () => { fit(); if (want != null) go(); });
  video.addEventListener('seeked', () => {
    if (want != null && want !== go.sent) return go();
    want = null; tell(); sync();
  });
  video.addEventListener('seeking', () => { hush(); if (want == null) tell(); });
  video.addEventListener('timeupdate', tell);

  // ---- 예전 결과: 영상 대신 프레임 ----
  function show() {
    let near = pics[0];
    for (const p of pics) { if (p.t > at + .01) break; near = p; }
    if (near && still.dataset.file !== near.file) { still.dataset.file = near.file; still.src = address(near.file); }
  }

  // ---- 화면 위의 네모 ----
  function fit() {
    const one = film ? video : still, w = film ? video.videoWidth : still.naturalWidth, h = film ? video.videoHeight : still.naturalHeight;
    if (!w) return;
    const size = Math.min(one.clientWidth / w, one.clientHeight / h);
    Object.assign(boxes.style, { left: `${(one.clientWidth - w * size) / 2}px`, top: `${(one.clientHeight - h * size) / 2}px`, width: `${w * size}px`, height: `${h * size}px` });
  }
  const sizer = new ResizeObserver(fit); sizer.observe(screen); still.onload = fit; video.addEventListener('resize', fit);
  function mark(rows) {
    boxes.replaceChildren(...rows.map(({ box: [x0, y0, x1, y1], text, color, on }) => {
      const one = make('div', on ? 'mark on' : 'mark', null, on ? make('b', y0 < .08 ? 'low' : '', text) : null);
      one.style.cssText = `left:${x0 * 100}%;top:${y0 * 100}%;width:${(x1 - x0) * 100}%;height:${(y1 - y0) * 100}%`;
      one.style.setProperty('--c', color);
      return one;
    }));
  }

  // ---- 해설 섞기. 방송에 섞는 mix.py와 같은 크기와 시간으로 원본 소리를 줄인다 ----
  let clips = [], mix = null, sound = null, duck, voice, playing = new Map(), base = null, chose = false, bad = 0;
  const ready = new Map();
  const level = t => Math.min(1, ...clips.map(({ start, end }) => {
    const { duck, before, after } = mix;
    if (t <= start - before || t >= end + after) return 1;
    return t < start ? 1 - (1 - duck) * (t - start + before) / before : t > end ? duck + (1 - duck) * (t - end) / after : duck;
  }));
  function load(clip) {
    if (!ready.has(clip.file)) ready.set(clip.file, fetch(address('voice/' + clip.file)).then(r => { if (!r.ok) throw Error(); return r.arrayBuffer(); }).then(b => sound.decodeAudioData(b)).catch(() => {
      ready.delete(clip.file); if (++bad === 1) set(note, '나레이션 음성 파일을 읽지 못했습니다.'); return null;
    }));
    return ready.get(clip.file);
  }
  const TAIL = '영상은 끝났고 나레이션이 이어지고 있습니다.';
  let tail = false;  // 영상이 끝난 뒤 남은 해설을 들려주는 중
  function hush() {
    base = null; tail = false; if (note.textContent === TAIL) set(note, '');
    for (const one of playing.values()) one?.stop();
    playing = new Map();
    if (duck) { duck.gain.cancelScheduledValues(0); duck.gain.setValueAtTime(1, sound.currentTime); }
  }
  /** 지금 재생 위치를 기준으로 앞으로 나올 해설과 소리 줄이기를 예약한다. */
  function sync() {
    if (sound) hush();
    if (!film || !both.checked || !clips.length || video.paused || video.seeking || video.readyState < 3) return;
    if (!sound) {
      sound = new AudioContext(); duck = sound.createGain(); voice = sound.createGain();
      sound.createMediaElementSource(video).connect(duck).connect(sound.destination); voice.connect(sound.destination); loud();
    }
    if (sound.state !== 'running') { sound.resume().then(sync); return; }
    const t = video.currentTime, clock = sound.currentTime, rate = video.playbackRate;
    base = { t, clock, rate };
    duck.gain.setValueAtTime(level(t), clock);
    const turns = clips.flatMap(c => [c.start - mix.before, c.start, c.end, c.end + mix.after]).filter(x => x > t).sort((a, b) => a - b);
    for (const x of turns) duck.gain.linearRampToValueAtTime(level(x), clock + (x - t) / rate);
    plan();
  }
  async function plan() {
    const mine = base, t = video.currentTime;
    for (const clip of clips) {
      if (clip.end <= t || clip.start > t + AHEAD * mine.rate || playing.has(clip)) continue;
      const group = playing; group.set(clip, null);
      load(clip).then(data => {
        if (!data || base !== mine) return;
        const when = mine.clock + (clip.start - mine.t) / mine.rate, late = Math.max(0, sound.currentTime - when) * mine.rate;
        if (late >= data.duration) return;
        const one = sound.createBufferSource(); one.buffer = data; one.playbackRate.value = mine.rate;
        one.connect(voice); one.start(Math.max(when, sound.currentTime), late); group.set(clip, one);
      });
    }
  }
  const watch = setInterval(() => {
    if (!base || video.paused) return;
    if (Math.abs(video.currentTime - base.t - (sound.currentTime - base.clock) * base.rate) > SLIP) sync(); else plan();
  }, 250);
  const loud = () => { if (voice) voice.gain.value = video.muted ? 0 : video.volume; };
  video.addEventListener('volumechange', loud);
  video.addEventListener('ratechange', () => { if (!tail) sync(); });
  video.addEventListener('playing', () => { alone.pause(); sound?.resume(); sync(); });
  for (const e of ['pause', 'waiting', 'ended']) video.addEventListener(e, () => {
    // 영상보다 늦게 끝나는 해설은 끝까지 들려준다
    const left = sound && video.ended ? [...playing].filter(([c, one]) => one && c.end > video.duration + .1).map(x => x[1]) : [];
    if (left.length && !tail) {
      const mine = playing; let more = left.length;
      base = null; tail = true; set(note, TAIL);
      for (const one of left) one.onended = () => { if (!--more && playing === mine) hush(); };
    } else if (sound && !tail) hush();
    tell();
  });
  both.onchange = () => { chose = true; sync(); };

  // ---- 해설 하나만 듣기 ----
  const alone = new Audio(); let ring = null;
  for (const e of ['ended', 'pause', 'error', 'play']) alone.addEventListener(e, () => ring?.(!alone.paused && !alone.ended && !alone.error));
  function solo(file, changed) {
    const same = alone.dataset.file === file && !alone.paused;
    alone.pause(); ring = changed;
    if (same) return;
    video.pause(); if (sound) hush();
    if (alone.dataset.file !== file) { alone.dataset.file = file; alone.src = address('voice/' + file); } else alone.currentTime = 0;
    alone.play().then(() => set(note, ''), why => { if (why.name === 'AbortError') return; changed(false); set(note, '음성을 재생하지 못했습니다.'); });
  }

  choice.hidden = true;
  return {
    box, video, seek, now, mark, solo, playable: () => film,
    /** 단추를 새로 그렸을 때, 듣고 있던 것이면 상태를 이어받는다. */
    listening(file, changed) { const on = alone.dataset.file === file && !alone.paused && !alone.ended; if (on) ring = changed; return on; },
    pictures(list) { pics = list; if (!film) show(); },
    /** 끌어서 넘기는 동안에는 멈춘다. 놓으면 하던 재생을 잇는다. */
    hold(on) { if (on) { held = film && !video.paused; if (held) video.pause(); } else if (held) { held = false; video.play().catch(() => { }); } },
    /** on: 해설을 새로 넣어 봤으니 함께 듣기를 켠다 */
    narration(rows, how, on) { clips = rows; mix = how; if (on) both.checked = true; choice.hidden = !film || !rows.length;
      if (!tail) return sync();
      for (const [c, one] of playing) if (one && !rows.some(r => r.file === c.file && r.start === c.start)) one.stop();  // 뺀 것만 멈춘다
    },
    /** 나레이션 탭에서는 함께 듣는 것이 기본이다. 사용자가 한 번 고르면 그대로 둔다. */
    suggest(on) { if (!chose && both.checked !== on) { both.checked = on; sync(); } },
    close() { over = true; clearInterval(watch); sizer.disconnect(); video.onerror = null; alone.pause(); hush(); sound?.close(); video.pause(); video.removeAttribute('src'); video.load(); },
  };
}
