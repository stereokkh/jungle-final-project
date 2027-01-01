// 결과: 원본 영상, 시간순 목록, 자세한 내용, 시간 줄. 네 탭이 같은 틀과 같은 재생 위치를 쓴다
import { areaColor, badge, BASE, button, enc, fine, fineRange, get, make, OBJECT, PUT, range, set, text } from '/web/common.js';
import player from '/web/player.js';
import rows from '/web/rows.js';
import strip from '/web/strip.js';
import timeline from '/web/timeline.js';
import { places, spare } from '/web/trial.js';

const LABELS = { frames: '프레임 인풋', audio: '오디오', ocr: 'OCR', voice: '나레이션' };
const SOUNDS = { speech: ['발화', '#4fd08b'], effect: ['효과음', '#ffb84d'], music: ['배경음악', '#ff7ac6'], other: ['기타', '#9aa1ab'] };
const GIVEN = { given: 'VLM에 전달함', error: 'VLM 요청 실패', lost: '답을 받지 못함', off: 'LLM API를 쓰지 않아 전달하지 않음', unsent: 'VLM에 전달하지 않음', skip: '요청하지 않고 건너뜀' };
const seconds = n => n == null ? '기록 없음' : `${n.toFixed(1)}초`;
function facts(list) {
  const box = make('dl', 'facts');
  for (const [name, value] of list) if (value != null && value !== '') box.append(make('dt', '', name), make('dd', '', null, value));
  return box;
}
const line = (when, words, side) => [make('span', 'when', when), make('span', 'what', words), side];

export default function result(app, name, tab) {
  let over = false, view = null, timer = 0, now = LABELS[tab] ? tab : 'frames';
  const back = make('a', 'back', '← 목록'); back.href = '#';
  const nav = make('nav', 'tabs'), links = {};
  for (const [key, label] of Object.entries(LABELS)) { links[key] = make('a', '', label); links[key].href = `#t/${enc(name)}/${key}`; nav.append(links[key]); }
  const note = make('p', 'muted', '결과를 불러오는 중입니다.'); note.setAttribute('role', 'status');
  app.append(make('header', 'bar', null, back, make('h1', '', name), nav), note);
  const light = () => { for (const key in links) { links[key].classList.toggle('on', key === now); if (key === now) links[key].setAttribute('aria-current', 'page'); else links[key].removeAttribute('aria-current'); } };
  light();

  (async function open() {
    try {
      const meta = await get(`/test/meta.json?name=${enc(name)}`);
      if (over) return;
      if (['wait', 'run', 'finish'].includes(meta.state)) { set(note, '아직 결과를 만들고 있습니다. 끝나면 바로 보여 드립니다.'); timer = setTimeout(open, 1500); return; }
      const bad = [meta.error, meta.trouble].filter(Boolean).join(' ');
      note.className = 'bad'; set(note, bad); note.hidden = !bad;
      view = build(app, name, meta); view.show(now);
    } catch (why) {
      if (over) return;
      note.className = 'bad'; set(note, why.message);
      if (why.offline) timer = setTimeout(open, 3000);
    }
  })();
  return {
    move(to, tab) { if (to !== name) return false; now = LABELS[tab] ? tab : 'frames'; light(); view?.show(now); return true; },
    close() { over = true; clearTimeout(timer); view?.close(); },
  };
}

function build(app, name, meta) {
  const version = Date.now(), address = file => `/out/${enc(name)}/${file.split('/').map(enc).join('/')}?v=${version}`;
  const loaded = {}, chosen = {};  // 탭마다 받은 자료와 고른 줄
  let tab = '', items = [], active = [], over = false, filled = null;
  const watch = player(meta, address, tick, () => { if (voices) { trying.clear(); put([], false); } });
  const list = rows((x, i) => TABS[tab].row(x.of, i), pick), track = timeline(meta.duration, t => watch.seek(t)), film = strip(meta, address, t => watch.seek(t), on => watch.hold(on));
  const trying = new Set();  // 넣어 보고 있는 빠진 해설. 화면을 나가면 사라진다
  let spots = new Map();
  const every = button('', () => { const all = extras(); put(all, !all.every(r => trying.has(r))); }), many = make('div', 'line tries', null, every, make('span', 'muted', '결과는 바뀌지 않습니다.'));
  const count = make('p', 'muted'), detail = make('section', 'detail');
  const body = make('div', 'result', null, watch.box, make('section', 'side', null, count, many, list.box), make('section', 'under', null, detail, track.box));
  app.append(body);

  const load = key => loaded[key] ??= get(`/test/${key}.json?name=${enc(name)}`).catch(why => { delete loaded[key]; throw why; });
  // 영상을 먼저 보여 주고, 다른 탭의 자료는 그 뒤에 받아 둔다
  const early = setTimeout(async () => { for (const key in TABS) { if (over) return; await load(key).catch(() => { }); } }, 800);
  load('frames').then(got => watch.pictures(got.batches.flatMap(b => b.frames).sort((a, b) => a.t - b.t))).catch(() => { });
  load('voice').then(got => { for (const h of got.hosts ?? []) people.set(h.n, h); watch.narration(clips(got), got.mix); }).catch(() => { });

  // ---- 빠진 해설 넣어 보기 ----
  let voices = null;
  const extras = () => watch.playable() && voices ? voices.rows.filter(spare) : [];
  const clips = got => [...got.rows.filter(r => r.state === 'placed' && r.file), ...[...spots].map(([r, x]) => ({ file: r.file, start: x.start, end: x.end }))];
  function put(some, on) {
    for (const r of some) if (on) trying.add(r); else trying.delete(r);
    spots = places(voices.rows, trying, meta.duration);
    watch.narration(clips(voices), voices.mix, on);
    if (tab !== 'voice') return;
    const was = some.length === 1 ? some[0] : items[chosen.voice]?.of, held = detail.contains(document.activeElement);
    items = TABS.voice.items(voices); active = []; filled = null; set(count, TABS.voice.count(voices, items)); offer();
    list.fill(items, true); track.fill(TABS.voice.lanes(voices, items));
    const i = Math.max(0, items.findIndex(x => x.of === was)); chosen.voice = i;
    tick.picking = true; tick(watch.now(), true); choose(i, true);
    if (on && some.length === 1) watch.seek(Math.max(0, spots.get(some[0]).start - 1));  // 바로 들어 볼 수 있게 조금 앞으로 간다
    tick.picking = false;
    if (held) detail.querySelector('.try')?.focus();
  }
  function offer() {
    const all = tab === 'voice' ? extras() : [];
    many.hidden = !all.length; set(every, all.every(r => trying.has(r)) ? `넣어 본 해설 ${all.length}개 모두 빼기` : `빠진 해설 ${all.length}개 모두 넣어 보기`);
  }
  function attempt(r) {
    if (!extras().includes(r)) return '';
    const on = trying.has(r), one = button(on ? '빼기' : '넣어 보기', () => put([r], !trying.has(r)), on ? 'try on' : 'try');
    one.setAttribute('aria-label', `영상에 나레이션 ${on ? '빼기' : '넣어 보기'}`);
    return one;
  }
  function sideOf(r) {
    const one = attempt(r), tag = badge(...PUT[r.state]);
    if (!one) return tag;
    one.tabIndex = -1;  // 글쇠로는 아래 자세한 내용의 단추를 쓴다
    return make('span', 'act', null, tag, one);
  }
  /** 넣어 본 자리가 어떤 자리인지 */
  function told(r) {
    const x = spots.get(r);
    if (!x) return '';
    const more = [x.past > .05 && `조용한 자리를 ${seconds(x.past)} 넘깁니다.`, x.over > .05 && `다른 해설과 ${seconds(x.over)} 겹칩니다.`, x.end > meta.duration + .05 && `영상이 끝난 뒤에도 ${seconds(x.end - meta.duration)} 이어집니다.`].filter(Boolean);
    return make('p', 'trying', `${fineRange(x.start, x.end)}에 넣어 보는 중입니다. ${more.join(' ')}`);
  }

  async function show(key) {
    tab = key; items = []; active = []; filled = null;
    body.className = `result ${key}`; many.hidden = true;
    list.fill([]); track.fill([]); watch.mark([]); detail.replaceChildren(); set(count, '불러오는 중입니다.'); count.className = 'muted';
    watch.suggest(key === 'voice');
    let got;
    try { got = await load(key); } catch (why) {
      if (tab !== key || over) return;
      set(count, `${LABELS[key]} 결과를 읽지 못했습니다: ${why.message}`); count.className = 'bad';
      return detail.replaceChildren(button('다시 시도', () => show(key)));
    }
    if (tab !== key || over) return;
    if (key === 'voice') { voices = got; offer(); }
    items = TABS[key].items(got); set(count, TABS[key].count(got, items));
    list.fill(items); track.fill(TABS[key].lanes(got, items));
    if (!items.length) detail.replaceChildren(make('p', 'muted', TABS[key].none(got)));
    tick(watch.now(), true);
    // 고른 것이 지금 시각에 걸쳐 있으면 그대로, 다른 탭에서 멀리 옮겨 왔으면 지금 시각의 것
    const x = items[chosen[key]], t = watch.now(), here = x && t >= Math.min(x.start, x.of.start ?? x.start) - .02 && t <= x.end + .02;
    if (items.length) choose(here ? chosen[key] : near(t));
  }
  /** 걸친 것이 없으면 바로 앞의 것 */
  const near = t => active.at(-1) ?? Math.max(0, items.findLastIndex(x => x.start <= t + .02));

  function tick(t, fresh = false) {
    track.move(t);
    if (!items.length) return;
    const was = active; active = [];
    for (let i = 0; i < items.length && items[i].start <= t + .02; i++) if (t < items[i].end) active.push(i);
    const same = was.length === active.length && was.every((x, i) => x === active[i]), last = items[chosen[tab]];
    if (!same || fresh) list.light(active, !fresh);
    // 재생이 새 줄에 들어가면 자세한 내용도 따라간다. 고른 묶음 안에 있는 동안에는 겹친 묶음으로 넘어가지 않는다
    if (tab === 'frames') { if (last && active.length && !(t >= last.of.start - .02 && t <= last.of.end)) choose(active.at(-1), true); }
    else if (last && !same && !fresh && !tick.picking) { const entered = active.filter(i => !was.includes(i)); if (entered.length && !entered.includes(chosen[tab])) choose(entered.at(-1), true); }
    if (tab === 'frames') film.move(t);
    if (tab === 'ocr' && (!same || fresh)) mark();
  }
  function mark() {
    watch.mark(active.map(i => items[i]).filter(x => x.of.box).map(x => ({ box: x.of.box, text: x.of.text, color: areaColor(meta.custom, 'ocr', x.of.area), on: items[chosen.ocr] === x })));
  }
  function choose(i, follow) {
    chosen[tab] = i; list.choose(i, follow);
    if (filled !== items[i]) { filled = items[i]; detail.replaceChildren(...TABS[tab].detail(items[i].of, i)); if (tab === 'frames') film.move(watch.now()); }
    if (tab === 'ocr') mark();
  }
  function pick(i) {
    if (!items[i]) return;
    choose(i); tick.picking = true;
    watch.seek(items[i].go ?? items[i].of.start); tick.picking = false;
    if (chosen[tab] !== i) choose(i);
  }
  function listen(file) {
    const one = button('', () => watch.solo(file, on => { say(on); }), 'listen');
    const say = on => { set(one, on ? '■ 멈추기' : '▶ 음성 듣기'); };
    say(watch.listening(file, on => say(on)));
    return one;
  }
  /** 눌러야 받아 오는 긴 글 */
  function fold(title, read) {
    const inside = make('pre'), box = make('details', '', null, make('summary', '', title), inside);
    box.ontoggle = async () => {
      if (!box.open || box.dataset.got) return;
      set(inside, '불러오는 중입니다.');
      try { set(inside, await read() || '비어 있습니다.'); box.dataset.got = 1; } catch (why) { set(inside, why.message); }
    };
    return box;
  }
  const folder = n => String(n).padStart(3, '0');
  const inputs = (n, state = 'given') => state === 'skip' ? [make('span', 'muted', '요청하지 않은 묶음이라 보낼 글을 만들지 않았습니다. 프레임과 사건은 다음 묶음으로 넘어갑니다.')] : state === 'off' || state === 'unsent' ? [fold('묶은 글 (VLM에 보내지 않음)', () => text(address(`${folder(n)}/send.txt`)))] : [
    fold('VLM에 보낸 글 (소리, 화면 글자, 객체)', () => text(address(`${folder(n)}/send.txt`))),
    fold('프롬프트 (지시문)', async () => (await load('voice')).guide || '저장된 지시문이 없습니다.'),
    fold('VLM 응답 원본', () => text(address(`${folder(n)}/answer.json`)))];

  const spans = (list, start, end) => list.map(of => ({ of, start: start(of), end: Math.max(end(of), start(of) + .05) }));

  const TABS = {
    frames: {
      items: got => spans(got.batches, b => b.own, b => b.end).map(x => ({ ...x, go: (x.of.frames.find(f => f.came !== 'again')?.t ?? x.of.own) + .005 })),
      count: got => `묶음 ${got.batches.length}개 · 프레임 ${got.batches.reduce((n, b) => n + b.frames.filter(f => !f.came).length, 0)}장`,
      none: () => '만들어진 프레임 묶음이 없습니다.',
      row: b => [make('span', 'what strong', `${range(b.start, b.end)} | ${b.frames.length} frames`), make('span', ['error', 'lost', 'unsent'].includes(b.state) ? 'side bad' : 'side muted', GIVEN[b.state])],
      lanes: got => [
        { name: '묶음', color: '#8892a0', items: got.batches.map((b, i) => ({ start: b.own, end: b.end, label: `${i + 1}`, faint: ['skip', 'off', 'unsent'].includes(b.state) })) },
        { name: '기본 프레임', color: BASE, items: got.batches.flatMap(b => b.frames.filter(f => f.kind === 'base' && !f.came).map(f => ({ start: f.t }))) },
        ...!meta.custom?.pixel?.length ? [] : [{ name: 'ROI 변화', color: areaColor(meta.custom, 'pixel', meta.custom?.pixel?.[0]?.name), items: got.batches.flatMap(b => b.frames.filter(f => !f.came).flatMap(f => f.areas.map(a => ({ start: f.t, color: areaColor(meta.custom, 'pixel', a) })))) }],
        { name: '객체 탐지', color: OBJECT, items: got.batches.flatMap(b => b.frames.filter(f => !f.came && f.why.some(w => w.kind !== 'pixel')).map(f => ({ start: f.t }))) }],
      detail: (b, i) => {
        film.fill(b.frames);
        const legend = make('div', 'legend', null, badge(`${meta.every}초 간격 기본`, BASE), ...(meta.custom?.pixel ?? []).map(p => badge(`ROI ${p.name}`, areaColor(meta.custom, 'pixel', p.name))), badge('객체 탐지', OBJECT));
        const said = b.why ? `${GIVEN[b.state]} (${b.why})` : GIVEN[b.state];
        return [make('div', 'line heading', null, make('h2', '', `묶음 ${i + 1} · ${range(b.start, b.end)}`), make('span', 'muted', said), legend),
          b.frames.length ? film.box : make('p', 'muted', '이 묶음에는 프레임이 없습니다.'),
          make('div', 'folds', null, ...inputs(b.n, b.state),
            b.dropped.length ? fold(`넣지 않은 프레임 ${b.dropped.length}장`, async () => b.dropped.map(d => `${fine(d.t)}  ${d.what} (${d.reason})`).join('\n')) : '')];
      },
    },
    audio: {
      items: got => spans(got.rows, r => r.start, r => r.end),
      count: (got, items) => `${items.length}개 · ${Object.entries(SOUNDS).map(([k, [label]]) => `${label} ${got.rows.filter(r => r.kind === k).length}`).join(' · ')}`,
      none: () => '분석된 말이나 소리가 없습니다. 소리 없이 공유했거나 조용한 영상일 수 있습니다.',
      row: r => line(fineRange(r.start, r.end), r.text, badge(...SOUNDS[r.kind])),
      lanes: got => Object.entries(SOUNDS).map(([k, [label, color]]) => ({ name: label, color, items: got.rows.filter(r => r.kind === k).map(r => ({ start: r.start, end: r.end, label: r.text })) })),
      detail: r => [make('div', 'line heading', null, make('h2', '', fineRange(r.start, r.end)), badge(...SOUNDS[r.kind])), make('p', 'big', r.text),
        facts([['길이', seconds(r.end - r.start)], ['화자', r.who], ['인식 점수', r.score == null ? null : `${Math.round(r.score * 100)}%`], ['들어간 묶음', batches(r.in)]])],
    },
    ocr: {
      items: got => spans(got.rows, r => r.start, r => r.end).map(x => ({ ...x, go: x.start + .006 })),  // 시각을 0.01초로 적어 앞 그림에 걸릴 수 있다
      count: (got, items) => `글자 ${items.length}개${got.boxes ? '' : ' · 좌표가 저장되지 않아 영상 위에 표시하지 못합니다'}`,
      none: () => '화면에서 읽은 글자가 없습니다.',
      row: r => line(fineRange(r.start, r.end), r.text, r.area ? badge(r.area, areaColor(meta.custom, 'ocr', r.area)) : ''),
      lanes: got => {
        const names = [...new Set(got.rows.map(r => r.area ?? ''))];
        return (names.length ? names : ['']).map(a => ({ name: a || '전체 화면', color: areaColor(meta.custom, 'ocr', a), items: got.rows.filter(r => (r.area ?? '') === a).map(r => ({ start: r.start, end: r.end, label: r.text })) }));
      },
      detail: r => [make('div', 'line heading', null, make('h2', '', fineRange(r.start, r.end)), r.area ? badge(r.area, areaColor(meta.custom, 'ocr', r.area)) : ''), make('p', 'big', r.text),
        facts([['처음 읽은 시각', fine(r.start)], ['탐지 영역', r.area || '전체 화면'], ['좌표', r.box ? where(r.box) : '저장되지 않음'], ['인식 점수', r.score == null ? null : `${Math.round(r.score * 100)}%`]])],
    },
    voice: {
      items: got => spans(got.rows, r => spots.get(r)?.start ?? r.at, r => spots.get(r)?.end ?? r.end ?? r.at + 1).map(x => ({ ...x, go: x.start })).sort((a, b) => a.start - b.start),
      count: (got, items) => got.on || items.length ? `해설 ${items.length}개 · 삽입 ${got.rows.filter(r => r.state === 'placed').length}개${spots.size ? ` · 넣어 봄 ${spots.size}개` : ''}${got.model ? ` · ${got.model}` : ''}${got.voice ? ` · ${got.voice}` : ''}${spotted(got)}` : 'LLM API를 쓰지 않은 테스트입니다.',
      none: got => got.on ? '만들어진 해설이 없습니다.' : 'LLM API를 사용하지 않고 분석해서 나레이션이 없습니다. 프레임, 오디오, OCR 결과는 볼 수 있습니다.',
      row: r => line(spots.has(r) ? `${fineRange(spots.get(r).start, spots.get(r).end)} 넣어 봄` : r.start == null ? `${fine(r.at)} 삽입 안 함` : fineRange(r.start, r.end), r.text || r.why || PUT[r.state][0], sideOf(r)),
      lanes: got => [
        { name: '나레이션', color: PUT.placed[1], items: got.rows.filter(r => r.start != null).map(r => ({ start: r.start, end: r.end, label: r.text })) },
        { name: '빠진 해설', color: '#ff8a3d', items: got.rows.filter(r => r.start == null && r.state !== 'empty').map(r => spots.has(r) ? { start: spots.get(r).start, end: Math.min(spots.get(r).end, meta.duration), color: PUT[r.state][1], label: r.text } : { start: r.at, color: PUT[r.state][1] }) },
        { name: '넣을 수 있는 자리', color: '#6b7683', items: got.slots.map(s => ({ start: s.start, end: s.end })) }],
      detail: r => [make('div', 'line heading', null, make('h2', '', r.start == null ? `${fine(r.at)} · 삽입하지 않음` : fineRange(r.start, r.end)), badge(...PUT[r.state]), r.file ? listen(r.file) : '', attempt(r)),
        make('p', 'big', r.text || '(해설 없음)'), r.why ? make('p', r.state === 'failed' ? 'bad' : 'muted', r.why) : '', told(r),
        facts([['음성 길이', r.file ? seconds(r.length) : '음성 없음'], ['VLM 응답', seconds(r.answer_took)], ['음성 생성', seconds(r.voice_took)],
          [r.live ? `시청자 화면 (${r.live}초 늦춤)` : '라이브였다면', r.behind == null ? null : r.behind ? `${r.behind.toFixed(1)}초 늦음` : '제때 나감'], ['근거 묶음', batches([r.n])], ['진행자', met(r.n)]]),
        make('div', 'folds', null, ...inputs(r.n))],
    },
  };
  const where = ([x0, y0, x1, y1]) => meta.size ? `왼쪽 위 (${Math.round(x0 * meta.size[0])}, ${Math.round(y0 * meta.size[1])}) · 크기 ${Math.round((x1 - x0) * meta.size[0])}×${Math.round((y1 - y0) * meta.size[1])}px`
    : `왼쪽 ${(x0 * 100).toFixed(1)}%, 위 ${(y0 * 100).toFixed(1)}%, 너비 ${((x1 - x0) * 100).toFixed(1)}%, 높이 ${((y1 - y0) * 100).toFixed(1)}%`;
  /** 진행자 사진을 넣은 테스트에서, 물어본 묶음 가운데 몇 번 알아봤는지 */
  function spotted(got) {
    if (!got.host) return '';
    const odd = got.hosts.filter(h => h.vague).length;
    return ` · 진행자(${got.host}) 보인다고 답함 ${got.hosts.filter(h => h.seen === 'yes').length}/${got.hosts.length}묶음${odd ? ` · 호칭 확인 필요 ${odd}묶음` : ''}`;
  }
  const people = new Map();
  function met(n) {
    const h = people.get(n);
    return h && [{ yes: '보임', no: '안 보임', unsure: '확실하지 않음' }[h.seen] + (h.where ? ` (${h.where})` : ''), h.called ? '이름으로 부름' : '', h.vague ? "'남자', '캐릭터' 같은 말을 씀. 진행자를 그렇게 부른 것인지 확인하세요" : ''].filter(Boolean).join(' · ');
  }
  /** 묶음 번호를 누르면 프레임 탭의 그 묶음으로 간다. */
  function batches(list) {
    const box = make('span', 'line');
    load('frames').then(got => box.append(...list.map(n => {
      const i = got.batches.findIndex(b => b.n === n);
      return button(`묶음 ${i + 1}`, () => { chosen.frames = i; watch.seek(got.batches[i].own + .005); location.hash = `t/${enc(name)}/frames`; }, 'link');
    }))).catch(() => { });
    return box;
  }
  return { show, close() { over = true; clearTimeout(early); watch.close(); list.close(); track.close(); } };
}
