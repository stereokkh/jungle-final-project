// 화면 공유와 탐지 범위 설정, 분석 시작과 종료
import areas from '/web/areas.js';
import person from '/web/host.js';
import viewer, { able, delays, LATE } from '/web/viewer.js';
import { ask, button, clock, enc, get, make, post, set, toast } from '/web/common.js';

// 이 화면이 가려져도 느려지지 않게 그림은 워커가 보낸다. 늘 가장 새 화면만 1초에 열 장까지 보낸다
const PICTURES = `${LATE}
let view = null, halt = false, end = () => { };
onmessage = ({ data }) => { if (data.stop) { halt = true; view?.stop(); end(); } else run(data); };
async function run({ frames, base, name, canvas, delay }) {
  if (canvas) view = await viewer(canvas, delay);
  let last = null, wake = null, ended = false;
  const reader = frames.getReader(), pad = new OffscreenCanvas(16, 16), pen = pad.getContext('2d'); let sent = false;
  const post = async (path, body) => {
    const answer = await fetch(base + path + '?name=' + encodeURIComponent(name), { method: 'POST', body });
    if (!answer.ok) throw Error((await answer.json()).error);
  };
  end = () => { ended = true; wake?.(); };
  (async () => {
    try { for (;;) { const { value, done } = await reader.read(); if (done || halt) { value?.close(); break; } view?.add(clockNow(), value); last?.close(); last = value; wake?.(); } }
    finally { ended = true; wake?.(); }
  })();
  try {
    // 압축기가 켜지는 데 2초쯤 걸린다. 그동안의 화면이 비지 않게, 켜진 뒤에 첫 그림을 보내 분석을 시작한다
    for (const until = clockNow() + 4000; view && !view.ready() && !ended && clockNow() < until;) await new Promise(ok => setTimeout(ok, 30));
    while (!ended) {
      if (!last) await new Promise(ok => { wake = ok; setTimeout(ok, 500); });
      if (!last) { if (!ended) { if (sent) view?.add(clockNow()); await post('/live/alive', ''); } continue; }  // 화면이 멈춰 있으면 새 그림이 오지 않는다
      const frame = last, began = performance.now(); last = null;
      const w = Math.min(1920, frame.displayWidth), h = Math.round(w * frame.displayHeight / frame.displayWidth);
      if (pad.width !== w || pad.height !== h) { pad.width = w; pad.height = h; }
      pen.drawImage(frame, 0, 0, w, h); frame.close();
      const picture = await pad.convertToBlob({ type: 'image/jpeg', quality: .9 }), left = clockNow();
      await post('/live/frame', picture);
      if (!sent) { sent = true; postMessage({ began: (left + clockNow()) / 2 }); }  // 분석은 이 그림이 닿은 때부터 센다
      await new Promise(ok => setTimeout(ok, Math.max(0, 95 - (performance.now() - began))));
    }
    if (!halt) postMessage({ ended: true });
  } catch (why) { if (!halt) postMessage({ error: why.message }); }
}`;
// 소리를 한 채널로 모아 0.25초씩 준다. 16kHz로 바꾸는 일은 AudioContext가 한다
const SOUND = `registerProcessor('take', class extends AudioWorkletProcessor {
  constructor() { super(); this.box = new Int16Array(4000); this.at = 0; }
  process([sides]) {
    const size = sides[0]?.length ?? 128;
    for (let i = 0; i < size; i++) {
      let v = 0;
      for (const side of sides) v += side[i] / sides.length;
      this.box[this.at++] = Math.max(-1, Math.min(1, v)) * 32767;
      if (this.at === 4000) { this.port.postMessage(this.box.slice()); this.at = 0; }
    }
    return true;
  }
});`;
const code = words => URL.createObjectURL(new Blob([words], { type: 'text/javascript' }));
const DONE = '분석을 끝냈습니다.';
const KEEP = '키는 이번 분석에만 쓰고 저장하지 않습니다.';
const TYPE = '직접 입력';  // 고르는 칸의 값. 모델 이름에는 한글이 들어가지 않아 겹치지 않는다
let secret = '';  // 이 탭을 닫거나 새로고침하면 사라진다. 어디에도 저장하지 않는다

export default function capture(app) {
  let shared = '', stream = null, file = null, sharing = {}, session = null, over = false, sending = null, picking = false, checking = false;
  const video = make('video'), stage = make('div', 'boxes'), start = button('분석 시작', begin, 'main big'), stop = button('분석 종료', () => finish(), 'danger big');
  const cover = make('button', 'cover', null, make('strong', '', '분석할 화면 선택'), make('span', '', '눌러서 공유할 탭, 창, 화면을 고르세요. 오디오도 함께 공유해야 말과 소리를 분석합니다.'));
  cover.type = 'button'; cover.onclick = choose;
  Object.assign(video, { muted: true, playsInline: true });
  const screen = make('div', 'screen', null, video, stage, cover);
  const change = button('화면 바꾸기', choose), upload = make('input'), fromFile = button('영상 파일로 분석', () => upload.click(), 'quiet');
  Object.assign(upload, { type: 'file', accept: '.mp4,.mkv,.mov,.webm', hidden: true });
  const source = make('span', 'muted'), note = make('p', 'bad'), status = make('div', 'status');
  note.setAttribute('role', 'alert'); status.setAttribute('role', 'status'); status.hidden = true;

  // ---- 설정 ----
  const setup = make('fieldset', 'setup'), panel = make('section'), roi = areas(stage, panel);
  const radio = (group, value, words, on) => { const one = make('input'); Object.assign(one, { type: 'radio', name: group, value, checked: on }); return [one, make('label', 'radio', null, one, words)]; };
  const two = radio('every', '2', '2초마다', true), three = radio('every', '3', '3초마다', false);
  const off = radio('api', 'off', '사용 안 함', true), on = radio('api', 'on', '사용', false);
  const key = make('input', 'secret'), inner = make('fieldset', 'inner'), keyNote = make('p', 'muted');
  Object.assign(key, { type: 'text', autocomplete: 'off', spellcheck: false, placeholder: 'API 키' }); key.setAttribute('aria-label', 'API 키');
  /** 목록에서 고르거나 직접 적는 모델 칸. free는 모델 없이 쓰는 첫 항목이다. */
  const chooser = (words, kind, free) => {
    const list = make('select'), typed = make('input'), told = make('p', 'told'), row = make('label', 'field', null, make('span', '', words), list);
    Object.assign(typed, { type: 'text', autocomplete: 'off', spellcheck: false, placeholder: 'gemini-로 시작하는 모델 이름', maxLength: 70, hidden: true });
    typed.setAttribute('aria-label', `${words} 모델 이름`); told.setAttribute('role', 'status'); told.hidden = true;
    const one = {
      free,
      parts: [row, typed, told],
      get value() { return list.value === TYPE ? typed.value.trim() : list.value; },
      get typing() { return list.value === TYPE; },
      fill(known, first) {
        list.replaceChildren(...free ? [new Option(one.free, '')] : [], ...Object.entries(known).map(([id, about]) => { const o = new Option(`${id} (${about})`, id); o.dataset.words = o.textContent; return o; }), new Option(TYPE, TYPE));
        if (first && !(first in known)) { list.value = TYPE; typed.value = first; } else list.value = first;
        typed.hidden = !one.typing;
      },
      /** 이 키로 못 쓰는 모델은 고를 수 없게 한다. */
      mark(bad) { for (const o of list.options) if (o.dataset.words) { const why = bad?.[o.value]; o.disabled = !!why; o.textContent = o.dataset.words + (why ? ' - 이 키로는 못 씀' : ''); } },
      tell(words, good) { set(told, words); told.hidden = !words; told.className = good ? 'told good' : 'told bad'; },
      focus: () => (one.typing ? typed : list).focus(),
    };
    list.onchange = () => { typed.hidden = !one.typing; one.tell(''); if (one.typing) typed.focus(); inspect(); };
    typed.oninput = () => { asked++; one.tell(''); };
    typed.onchange = () => inspect();
    return one;
  };
  const late = delays();
  const model = chooser('LLM 모델', 'model'), voice = chooser('해설 목소리', 'tts', '없음: 윈도우 목소리 (무료)');
  inner.disabled = true;
  inner.append(make('label', 'field', null, make('span', '', 'API Key'), key), keyNote, ...model.parts, ...voice.parts, make('label', 'field', null, make('span', '', '시청자 화면'), late),
    make('p', 'muted', '사용하면 묶음에 든 프레임과 글이 구글(Gemini API)로 전송되고 요금이 들 수 있습니다.'));
  off[0].onchange = on[0].onchange = () => { inner.disabled = !on[0].checked; host.api(on[0].checked); named(); if (on[0].checked) { key.focus(); inspect(); } };
  key.onchange = () => inspect();
  let asked = 0, wrong = null;  // wrong은 고쳐야 할 칸. 잠긴 동안에는 커서를 옮길 수 없어 적어 둔다
  /** 키와 모델이 맞는지 구글의 모델 목록으로 확인한다(요금 없음). 써도 되면 true. strict면 확인하지 못한 까닭도 알린다. */
  async function inspect(strict = false) {
    const mine = ++asked, use = key.value.trim() || secret;
    wrong = null;
    if (!on[0].checked) return true;
    const no = (why, one) => { if (strict) { say(why); wrong = one; } return false; };
    const clear = () => [model, voice].forEach(one => { one.mark(); one.tell(''); });
    if (!use && !known) { clear(); set(keyNote, KEEP); keyNote.className = 'muted'; return no('API 키를 입력해 주세요.', key); }
    const sent = { model: model.value, tts: voice.value };
    set(keyNote, '키와 모델을 확인하는 중입니다.');
    let got;
    try { got = await post('/models', JSON.stringify({ key: use, ...sent })); }
    catch (why) { if (mine !== asked) return false; clear(); set(keyNote, why.message); keyNote.className = 'bad'; return no(why.message, key); }
    if (mine !== asked || sent.model !== model.value || sent.tts !== voice.value) return false;  // 그사이 다른 것을 골랐다
    keyNote.className = 'muted';
    set(keyNote, got.sure ? `✓ 쓸 수 있는 키입니다. ${KEEP}` : '구글에 닿지 못해 키를 확인하지 못했습니다.');
    let fine = true;
    for (const [one, kind] of [[voice, 'tts'], [model, 'model']]) {
      one.mark(got[kind]);
      const why = one.value ? got[kind][one.value] : one.typing ? '모델 이름을 적어 주세요.' : '';
      one.tell(why || (one.typing ? '✓ 쓸 수 있는 모델입니다.' : ''), !why);
      if (why) { fine = false; no(`${one === model ? 'LLM 모델' : '목소리 모델'}: ${why}`, one); }
    }
    return fine;
  }
  setup.append(make('section', '', null, make('h2', '', '탐지 범위 (ROI)'), panel),
    make('section', '', null, make('h2', '', '프레임 간격'), make('div', 'line', null, two[1], three[1])),
    make('section', '', null, make('h2', '', 'LLM API'), make('div', 'line', null, off[1], on[1]), inner));
  const who = make('fieldset', 'setup'), chosen = make('span', 'muted'), side = make('div', 'right'), tabs = {};
  const turn = key => { for (const [k, [tab, box]] of Object.entries(tabs)) { box.hidden = k !== key; tab.classList.toggle('on', k === key); tab.setAttribute('aria-selected', k === key); tab.tabIndex = k === key ? 0 : -1; } };
  for (const [key, label, box] of [['setup', '분석 설정', setup], ['host', '진행자', who]]) { const tab = button(label, () => turn(key)); tab.setAttribute('role', 'tab'); tab.id = `tab-${key}`; tabs[key] = [tab, box]; box.setAttribute('role', 'tabpanel'); box.setAttribute('aria-labelledby', tab.id); }
  const row = make('div', 'tabs', null, ...Object.values(tabs).map(([tab]) => tab)); row.setAttribute('role', 'tablist');
  row.onkeydown = e => { if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return; const next = tabs.setup[1].hidden ? 'setup' : 'host'; turn(next); tabs[next][0].focus(); };
  side.append(row, setup, who); turn('setup');
  let host = null; host = person(who, video, () => named(), () => turn('host'));  // 만드는 동안에도 named가 불린다
  /** 시작 단추 옆에 누구를 등록했는지 보여 준다. 탭을 열지 않아도 빠뜨린 것을 알 수 있다. */
  function named() { if (host) set(chosen, host.on ? `진행자: ${host.label}${on[0].checked ? '' : ' (LLM API를 켜야 알아봄)'}` : '진행자: 등록 안 함'); }
  let known = false;
  get('/api.json').then(got => {
    model.fill(got.known.model, got.model); if (!got.windows) voice.free = '없음: 글만 남김';
    voice.fill(got.known.tts, ''); known = got.key;
    set(keyNote, secret ? '이 탭에서 입력한 키를 계속 씁니다. 바꾸려면 새로 입력하세요.' : known ? '비워 두면 이 PC의 환경변수에 있는 키를 씁니다.' : '키는 이번 분석에만 쓰고 저장하지 않습니다.');
    if (got.on) { on[0].checked = true; inner.disabled = false; host.api(true); named(); inspect(); }
  }).catch(why => say(why.message));

  const back = make('a', 'back', '← 목록'); back.href = '#';
  app.append(make('header', 'bar', null, back, make('h1', '', '화면 공유 및 ROI 설정')),
    make('div', 'work', null, make('div', 'left', null, screen, make('div', 'line', null, change, fromFile, upload, source), note, status, make('div', 'line acts', null, start, stop, chosen)), side));
  const say = words => { set(note, words); note.hidden = !words; };
  host.api(on[0].checked); named(); say(''); draw();

  function draw() {
    const ready = !!(stream || file), run = !!session;
    if (run) back.removeAttribute('href'); else back.href = '#';
    cover.hidden = ready || run; cover.disabled = run || picking; stage.hidden = !ready || !video.videoWidth || !!session?.view;
    change.hidden = !ready; change.disabled = fromFile.disabled = setup.disabled = who.disabled = run || picking || checking;
    start.disabled = !ready || run || picking || checking; stop.disabled = !run || !!session.stopping;
    back.classList.toggle('off', run); back.setAttribute('aria-disabled', run);
    video.controls = !!file && !run;
    roi.lock(run); app.classList.toggle('running', run);
  }

  // ---- 화면 고르기 ----
  async function choose() {
    say('');
    if (!navigator.mediaDevices?.getDisplayMedia || !window.MediaStreamTrackProcessor) return say('이 브라우저에서는 화면을 받을 수 없습니다. Chrome이나 Edge로 열어 주세요.');
    picking = true; draw();
    try {
      const stay = window.CaptureController && new CaptureController();
      stay?.setFocusBehavior?.('focus-capturing-application');  // 고른 탭으로 넘어가지 않고 이 화면에 남는다
      const got = await navigator.mediaDevices.getDisplayMedia({ ...stay && { controller: stay },
        video: { frameRate: 30 }, audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, suppressLocalAudioPlayback: true, restrictOwnAudio: true },
        systemAudio: 'include', selfBrowserSurface: 'exclude' });
      if (over) return got.getTracks().forEach(t => t.stop());
      release();
      stream = got; video.srcObject = got; video.play().catch(() => { });
      const [picture] = got.getVideoTracks(), how = got.getAudioTracks()[0]?.getSettings() ?? {}, tab = picture.getSettings().displaySurface === 'browser';
      sharing = { tab, alone: !got.getAudioTracks().length || tab || how.restrictOwnAudio === true };
      video.muted = !(tab && how.suppressLocalAudioPlayback === true);  // 공유한 탭의 소리는 그 탭에서 꺼지므로 여기서 들려준다
      set(source, '고른 화면을 불러오는 중입니다.');
      shared = got.getAudioTracks().length ? '화면과 소리를 공유하고 있습니다.' : '소리 없이 공유하고 있어 말과 소리는 분석하지 못합니다. 넣으려면 화면을 다시 고르며 오디오 공유를 켜세요.';
      picture.onended = () => {
        if (stream !== got) return;
        if (session) return finish('화면 공유가 끊겨 분석을 끝냈습니다.');
        release(); draw(); say('화면 공유가 끊겼습니다. 화면을 다시 골라 주세요.');
      };
    } catch (why) { say(why.name === 'NotAllowedError' ? '화면을 고르지 않았습니다.' : `화면을 받지 못했습니다: ${why.message}`); }
    picking = false; if (!over) draw();
  }
  upload.onchange = () => {
    const [one] = upload.files; upload.value = '';
    if (!one) return;
    if (!/\.(mp4|mkv|mov|webm)$/i.test(one.name)) return say('넣을 수 있는 파일은 mp4, mkv, mov, webm입니다.');
    if (one.size > 2 ** 31) return say('2GB보다 큰 파일은 넣을 수 없습니다.');
    say(''); release(); file = one; video.muted = true; video.src = URL.createObjectURL(one); set(source, one.name); draw();
  };
  function release() {
    const old = stream; stream = file = null;
    old?.getTracks().forEach(t => { t.onended = null; t.stop(); });
    if (video.src) URL.revokeObjectURL(video.src);
    video.srcObject = null; video.removeAttribute('src'); video.load(); set(source, '');
  }
  /** 영상은 비율을 지키며 가운데에 놓인다. 그림이 실제로 그려진 자리에 네모를 맞춰야 분석하는 자리와 같다. */
  function fit() {
    const w = video.videoWidth, h = video.videoHeight;
    stage.hidden = !w || !!session?.view;
    if (!w) return;
    const size = Math.min(video.clientWidth / w, video.clientHeight / h);
    Object.assign(stage.style, { left: `${(video.clientWidth - w * size) / 2}px`, top: `${(video.clientHeight - h * size) / 2}px`, width: `${w * size}px`, height: `${h * size}px` });
  }
  const watcher = new ResizeObserver(fit); watcher.observe(video);
  video.addEventListener('resize', fit); video.addEventListener('loadedmetadata', () => { fit(); if (stream) set(source, shared); });
  video.onerror = () => { if (file) say('이 브라우저에서 미리 볼 수 없는 영상이라 탐지 범위를 그릴 수 없습니다. 저장해 둔 범위를 고르거나 전체 화면으로 분석할 수는 있습니다.'); };

  // ---- 분석 ----
  async function begin() {
    say('');
    const typed = key.value.trim(), use = on[0].checked;
    if (use) {
      checking = true; draw();
      const fine = await inspect(true).finally(() => { checking = false; if (!over) draw(); });
      if (over || !stream && !file) return;
      if (!fine) wrong?.focus();
      if (!fine) return note.textContent || say('설정이 바뀌었습니다. 다시 시작해 주세요.');
    }
    if (typed) secret = typed;
    const plan = { every: +app.querySelector('[name=every]:checked').value, custom: roi.value(), delay: +late.value, api: use ? { on: true, key: secret, model: model.value, voice: voice.value ? 'gemini' : 'windows', tts: voice.value } : { on: false } };
    const mine = session = { stopping: false, sending: false };
    draw(); status.hidden = false; status.replaceChildren(make('strong', '', '분석을 시작하는 중입니다.'));
    try {
      if (use) plan.host = await host.give();
      if (mine.stopping || over) return;
      if (file) return await send(mine, plan);
      const got = await post('/live/start?every=' + plan.every, JSON.stringify(plan));
      Object.assign(mine, { name: got.name, mix: got.mix, delay: use && able() ? plan.delay : 0 });
      if (mine.stopping || over) return await post('/live/stop?name=' + enc(mine.name));
      key.value = '';
      watch(mine);
    } catch (why) {
      if (session !== mine || over) return;
      session = null; status.hidden = true; draw(); say(why.message);
    }
  }
  function send(mine, plan) {
    return new Promise((done, fail) => {
      const line = sending = new XMLHttpRequest();  // fetch로는 얼마나 올렸는지 알 수 없다
      const bar = make('progress'), words = make('strong');
      status.replaceChildren(words, bar);
      line.upload.onprogress = e => { bar.value = e.loaded / (e.total || 1); set(words, `영상을 올리는 중 ${Math.floor(bar.value * 100)}%`); };
      line.onerror = () => fail(Error('올리다가 끊겼습니다. 서버가 켜져 있는지 확인해 주세요.'));
      line.onabort = () => done();
      line.onload = () => {
        let got = {}; try { got = JSON.parse(line.responseText); } catch { }
        if (line.status !== 200) return fail(Error(got.error ?? `서버가 받지 못했습니다(${line.status}).`));
        session = null; key.value = ''; toast('영상을 넣었습니다. 분석은 뒤에서 이어집니다.'); location.hash = ''; done();
      };
      line.open('POST', `/upload?name=${enc(file.name)}&every=${plan.every}`);
      line.setRequestHeader('X-Setup', enc(JSON.stringify({ custom: plan.custom, api: plan.api, host: plan.host })));
      line.send(file);
    });
  }

  /** 모델이 켜지면 그림과 소리를 보내기 시작한다. */
  async function feed(mine) {
    mine.sending = true;
    const [picture] = stream.getVideoTracks(), [sound] = stream.getAudioTracks();
    const { readable } = new MediaStreamTrackProcessor({ track: picture, maxBufferSize: 1 });
    mine.worker = new Worker(code(PICTURES));
    mine.worker.onmessage = ({ data }) => {
      if (data.began) return mine.view?.begin(data.began);
      if (data.shown) { video.muted = true; return mine.view?.show(); }
      if (data.dark) return say(`시청자 화면을 그리지 못했습니다: ${data.dark} 분석은 계속합니다.`);
      if (!mine.stopping) finish(data.error ? `분석을 끝냈습니다: ${data.error}` : '화면 공유가 끊겨 분석을 끝냈습니다.');
    };
    if (mine.delay) {
      const view = mine.view = viewer(screen, { ...sharing, name: mine.name, delay: mine.delay, mix: mine.mix, track: sound });
      video.muted = true; stage.hidden = true; status.before(view.box);
    }
    mine.worker.postMessage({ frames: readable, base: location.origin, name: mine.name, canvas: mine.view?.paper, delay: mine.delay * 1000 }, [readable, ...mine.view ? [mine.view.paper] : []]);
    if (!sound) return;
    try {
      const audio = mine.audio = new AudioContext({ sampleRate: 16000 });
      await audio.audioWorklet.addModule(code(SOUND));
      const take = new AudioWorkletNode(audio, 'take', { numberOfOutputs: 0 });
      let waiting = [], busy = false;
      take.port.onmessage = async ({ data }) => {
        waiting.push(data);
        if (busy || mine.stopping) return;
        busy = true;
        try { while (waiting.length) { const some = waiting; waiting = []; await post('/live/sound?name=' + enc(mine.name), new Blob(some)); } } catch { }  // 끊긴 것은 그림 쪽과 watch가 알린다
        busy = false;
      };
      audio.createMediaStreamSource(new MediaStream([sound])).connect(take);
      await audio.resume();
    } catch (why) { say(`소리를 받지 못했습니다: ${why.message}`); }
  }

  /** 0.25초마다 서버의 상태를 묻는다. */
  async function watch(mine) {
    let lost = 0;
    while (session === mine && !mine.stopping && !over) {
      try {
        const got = await get('/live.json');
        if (session !== mine || mine.stopping) return;
        lost = 0;
        if (got.name !== mine.name) return leave(mine, '서버가 다시 켜져서 분석이 끊겼습니다.');
        if (got.state === 'fail') return leave(mine, `분석이 멈췄습니다: ${got.error}`);
        if (got.state === 'done' || got.state === 'ending') return leave(mine, '화면이 들어오지 않아 분석을 끝냈습니다.');
        if (!mine.sending && (got.state === 'ready' || got.state === 'on')) feed(mine);
        mine.view?.add(got.voices); tell(got);
      } catch (why) { if (++lost > 10) return leave(mine, why.message); }
      await new Promise(ok => setTimeout(ok, 250));
    }
  }
  function tell(got) {
    if (got.state !== 'on') return status.replaceChildren(make('strong', '', got.state === 'ready' ? '화면이 들어오기를 기다립니다.' : '모델을 켜는 중입니다. 10~25초쯤 걸리고, 켜지면 바로 분석을 시작합니다.'), make('progress'));
    const facts = [`묶음 ${got.bundles}개 완성`, `지금 묶음에 프레임 ${got.frames + got.events.length}장`, got.sound ? '소리 들어옴' : '소리 없음',
      got.read == null ? '화면 글자 아직 못 읽음' : `화면 글자 ${got.read}초 전까지 읽음`, ...Object.entries(got.pixels ?? {}).map(([k, v]) => `${k} ${v}% 바뀜`),
      ...got.vlm ? [`해설 답 ${got.vlm.answers}개${got.vlm.waiting ? `, 기다리는 중 ${got.vlm.waiting}개` : ''}`] : ['LLM API 사용 안 함']];
    const said = got.words.at(-1);
    status.replaceChildren(make('strong', 'live', `분석 중 ${clock(got.t)}`), make('ul', 'facts', null, ...facts.map(x => make('li', '', x))),
      said ? make('p', 'muted', `방금 들은 말: ${said}`) : '', got.vlm?.error ? make('p', 'bad', `해설 오류: ${got.vlm.error}`) : '');
  }

  function quiet(mine, tail) {
    mine.stopping = true;
    if (tail) mine.worker.postMessage({ stop: true }); else { mine.worker?.terminate(); mine.view?.close(); }
    if (mine.audio && mine.audio.state !== 'closed') mine.audio.close();
  }
  function leave(mine, words) { quiet(mine); session = null; toast(words, true); location.hash = ''; }
  /** 늦춰 둔 시청자 화면을 끝까지 튼다. 그동안 서버는 마지막 묶음의 해설과 결과를 만든다. */
  async function rest(mine, words) {
    const skip = button('기다리지 않고 목록으로', () => away()), head = make('strong');
    const away = () => { if (session !== mine) return; quiet(mine); session = null; toast(words); location.hash = ''; };
    status.replaceChildren(head, words === DONE ? '' : make('p', 'bad', words), make('p', 'muted', '마지막 부분까지 해설을 만들어 넣고 있습니다. 시청자 화면이 끝나면 목록으로 돌아갑니다.'), make('div', 'line', null, skip));
    status.setAttribute('aria-live', 'off');  // 남은 초가 바뀔 때마다 읽으면 나레이션을 가린다
    mine.view.finish(away); draw();
    let lost = 0;
    while (session === mine && !over) {
      const left = mine.view.left(); set(head, left ? `분석 종료 · 시청자 화면 ${left}초 남음` : '분석 종료 · 마지막 해설을 기다리는 중');
      const got = await get('/live.json').catch(() => null);
      if (session !== mine) return;
      lost = got ? 0 : lost + 1;
      if (lost > 12) return leave(mine, '서버에 닿지 못해 분석이 끊겼습니다.');
      if (got?.name === mine.name && got.state === 'fail') return leave(mine, `분석이 멈췄습니다: ${got.error}`);
      if (got?.name === mine.name) mine.view.add(got.voices);
      if (got && (got.name !== mine.name || got.state === 'done')) mine.view.made();
      await new Promise(ok => setTimeout(ok, 250));
    }
  }
  /** 입력을 끊는다. 시청자 화면이 없으면 바로 목록으로 간다. 남은 일은 서버가 이어서 한다. */
  function finish(words = DONE) {
    const mine = session;
    if (!mine || mine.stopping) return;
    const tail = !!mine.view && !over;
    quiet(mine, tail);
    if (sending && !mine.name) { sending.abort(); session = null; status.hidden = true; return draw(); }  // 올리던 파일은 서버가 버린다
    if (mine.name) post('/live/stop?name=' + enc(mine.name)).catch(() => { });  // 이미 끝났으면 멈출 것이 없다
    if (tail) return rest(mine, words);  // 공유는 끝까지 붙들어 둔다. 놓으면 그 탭의 소리가 다시 나와 겹쳐 들린다
    session = null; toast(words); location.hash = '';
  }
  const guard = e => { if (session && !session.stopping) e.preventDefault(); };
  addEventListener('beforeunload', guard);
  return {
    async mayLeave() {
      if (!session || session.stopping) return true;  // 끝난 뒤에는 남은 화면을 보지 않고 가도 결과가 그대로 남는다
      if (!await ask('분석을 끝낼까요?', ['다른 화면으로 가면 지금까지 분석한 것만 결과로 남습니다.'], '분석 종료')) return !session;
      finish(); return true;
    },
    close() {
      over = true; if (session) quiet(session);
      session = null; removeEventListener('beforeunload', guard); watcher.disconnect(); release(); host.close();
    },
  };
}
