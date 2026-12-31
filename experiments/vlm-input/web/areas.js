// 탐지 범위(ROI) 편집. 화면 위에 네모를 그리고 옮긴다. 값은 화면을 1로 본 비율이라 분석하는 자리와 같다.
import { ask, button, colorOf, get, enc, make, post, set } from '/web/common.js';

const THIN = .006, WHOLE = [0, 0, 1, 1];
const NEW = { ocr: ['ocr', [.35, .4, .65, .5]], pixel: ['픽셀', [.4, .9, .6, .94]] };
const blank = () => ({ name: '', ocr: [], pixel: [], object: null });
const free = (rows, word) => { let n = 1; while (rows.some(r => r.name === word + n)) n++; return word + n; };

/** stage: 네모를 놓을 자리(그림이 실제로 그려진 곳에 맞춘 것), panel: 오른쪽 설정 칸 */
export default function areas(stage, panel) {
  let customs = [], was = '', draft = blank(), dirty = false, parts = [], locked = false;
  const pick = make('select'), name = make('input'), save = button('저장', store), drop = button('설정 지우기', remove, 'quiet'), note = make('p', 'muted');
  pick.setAttribute('aria-label', '저장한 탐지 범위'); name.maxLength = 20; name.setAttribute('aria-label', '설정 이름'); note.setAttribute('role', 'status');
  const rows = { ocr: make('div'), pixel: make('div'), object: make('div') };
  const none = { ocr: make('p', 'muted', '추가하지 않으면 화면 전체를 읽습니다.'), pixel: make('p', 'muted', '추가하지 않으면 픽셀 변화는 보지 않습니다.') };
  const hint = make('p', 'muted', '칸 안에서 이만큼 넘게 바뀌면 프레임을 더합니다.');
  const nameLine = make('div', 'line fill', null, name, save, drop);
  panel.append(make('div', 'line fill', null, pick), nameLine, note,
    make('h3', '', '픽셀 변화'), none.pixel, rows.pixel, hint, button('+ 픽셀 칸 추가', () => add('pixel'), 'wide'),
    make('h3', '', '글자 읽기 (OCR)'), none.ocr, rows.ocr, button('+ 글자 칸 추가', () => add('ocr'), 'wide'),
    make('h3', '', '객체 탐지'), rows.object);

  const tell = (words, bad) => { set(note, words); note.className = bad ? 'bad' : 'muted'; };

  function take(want) {
    const one = customs.find(c => c.name === want);
    was = one?.name ?? ''; draft = one ? structuredClone(one) : blank(); dirty = false;
    try { localStorage.custom = was; } catch { }
    pick.replaceChildren(new Option('기본 (전체 화면)', ''), ...customs.map(c => new Option(c.name, c.name)));
    tell(''); paint();
  }
  /** 기본 설정은 고치지 않고 새 설정으로 시작한다. */
  function touch() {
    if (!draft.name) draft.name = free(customs, '커스텀 ');
    dirty = true; tell('저장하지 않아도 이번 분석에는 화면에 보이는 그대로 쓰입니다.');
    heads();
  }
  function heads() {
    nameLine.hidden = !draft.name; if (name.value !== draft.name) name.value = draft.name;
    drop.hidden = !was; save.disabled = !dirty;
    if (draft.name && !was && ![...pick.options].some(o => o.value === '\n')) pick.append(new Option('새 설정', '\n'));
    pick.value = was || (draft.name ? '\n' : '');
  }
  function paint() {
    const some = kind => draft[kind].map((one, i) => ({ kind, one, color: colorOf(kind, i) }));
    parts = [{ kind: 'object', one: { name: '객체 탐지', box: draft.object ?? WHOLE }, color: colorOf('object') }, ...some('ocr'), ...some('pixel')];
    for (const kind of ['ocr', 'pixel', 'object']) rows[kind].replaceChildren(...parts.filter(p => p.kind === kind).map(line));
    for (const kind of ['ocr', 'pixel']) none[kind].hidden = draft[kind].length > 0;
    hint.hidden = !draft.pixel.length;
    stage.replaceChildren(...parts.map(square));
    heads();
  }
  function line(p) {
    const row = p.row = make('div', 'area'); row.style.setProperty('--c', p.color);
    if (p.kind === 'object') {
      const whole = button('전체로', () => { draft.object = null; touch(); paint(); });
      p.note = () => { set(words, draft.object ? '정한 칸 안에서만 찾음' : '화면 전체에서 찾음'); whole.hidden = !draft.object; };
      const words = make('span'); row.append(words, whole); p.note();
    } else {
      const word = make('input'); word.value = p.one.name; word.maxLength = 20; word.setAttribute('aria-label', '칸 이름');
      word.oninput = () => { p.one.name = word.value; set(p.title, word.value); touch(); };
      row.append(word);
      if (p.kind === 'pixel') {
        const most = make('input'); Object.assign(most, { type: 'number', min: 1, max: 100, value: p.one.percent }); most.setAttribute('aria-label', `${p.one.name} 바뀐 정도(%)`);
        most.oninput = () => { p.one.percent = most.valueAsNumber; touch(); };
        row.append(most, make('span', '', '%'));
      }
      const gone = button('✕', () => { draft[p.kind] = draft[p.kind].filter(x => x !== p.one); touch(); paint(); });
      gone.setAttribute('aria-label', `${p.one.name} 지우기`); row.append(gone);
    }
    row.onpointerdown = () => choose(p); row.addEventListener('focusin', () => choose(p));
    return row;
  }
  function square(p) {
    const box = p.box = make('div', 'box' + (p.kind === 'object' ? ' wide' : '')); box.style.setProperty('--c', p.color);
    box.tabIndex = 0; box.setAttribute('role', 'group'); box.setAttribute('aria-label', `${p.one.name} 칸. 방향키로 옮기고 Shift와 방향키로 크기를 바꿉니다`);
    box.append(p.title = make('b', '', p.one.name), ...['lt', 't', 'rt', 'r', 'rb', 'b', 'lb', 'l'].map(at => { const i = make('i'); i.dataset.at = at; return i; }));
    box.onfocus = () => choose(p);
    box.onpointerdown = e => {
      if (locked || e.button) return;
      e.preventDefault(); box.focus({ preventScroll: true }); box.setPointerCapture(e.pointerId);
      const at = e.target.dataset.at ?? '', first = [...p.one.box], whole = stage.getBoundingClientRect();
      if (!whole.width || !whole.height) return;
      box.onpointermove = m => move(p, first, at, (m.clientX - e.clientX) / whole.width, (m.clientY - e.clientY) / whole.height);
      box.onpointerup = box.onpointercancel = () => { box.onpointermove = null; };
    };
    box.onkeydown = e => {
      const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (!step || locked) return;
      e.preventDefault(); move(p, [...p.one.box], e.shiftKey ? 'rb' : '', step[0] * .003, step[1] * .003);
    };
    spread(p);
    return box;
  }
  /** at이 비었으면 통째로 옮기고, 아니면 그 변(l, t, r, b)만 옮긴다. 화면 밖으로는 나가지 않는다. */
  function move(p, [x0, y0, x1, y1], at, dx, dy) {
    const keep = (v, low, high) => Math.min(Math.max(v, low), high);
    if (!at) { dx = keep(dx, -x0, 1 - x1); dy = keep(dy, -y0, 1 - y1); }
    const box = at ? [at.includes('l') ? keep(x0 + dx, 0, x1 - THIN) : x0, at.includes('t') ? keep(y0 + dy, 0, y1 - THIN) : y0,
      at.includes('r') ? keep(x1 + dx, x0 + THIN, 1) : x1, at.includes('b') ? keep(y1 + dy, y0 + THIN, 1) : y1] : [x0 + dx, y0 + dy, x1 + dx, y1 + dy];
    if (box.every((v, i) => Math.abs(v - p.one.box[i]) < 1e-6)) return;
    p.one.box = box; if (p.kind === 'object') { draft.object = box; p.note(); }
    touch(); spread(p);
  }
  function spread(p) {
    const [x0, y0, x1, y1] = p.one.box, to = v => `${v * 100}%`;
    Object.assign(p.box.style, { left: to(x0), top: to(y0), width: to(x1 - x0), height: to(y1 - y0) });
    p.box.classList.toggle('low', y0 < .05);
  }
  function choose(p) { for (const x of parts) { x.row.classList.toggle('on', x === p); x.box.classList.toggle('on', x === p); } }
  function add(kind) {
    const [word, [x0, y0, x1, y1]] = NEW[kind], down = kind === 'ocr' ? draft.ocr.length % 5 * .09 : -(draft.pixel.length % 5) * .06;
    const one = { name: free(draft[kind], word), box: [x0, y0 + down, x1, y1 + down], ...kind === 'pixel' ? { percent: 30 } : {} };
    draft[kind].push(one); touch(); paint();
    parts.find(p => p.one === one).box.focus({ preventScroll: true });
  }
  async function store() {
    save.disabled = true;
    try {
      const got = await post('/custom?was=' + enc(was), JSON.stringify(draft));
      customs = got.customs; take(got.saved); tell('저장했습니다.');
    } catch (why) { save.disabled = !dirty; tell(why.message, true); }
  }
  async function remove() {
    if (!await ask('탐지 범위 설정을 지울까요?', [was, '되돌릴 수 없습니다. 이미 만든 결과는 그대로 남습니다.'], '지우기')) return;
    try { customs = (await post('/custom/delete?name=' + enc(was))).customs; take(''); } catch (why) { tell(why.message, true); }
  }
  name.oninput = () => { draft.name = name.value; dirty = true; save.disabled = false; };
  pick.onchange = async () => {
    const want = pick.value;
    if (dirty && !await ask('고친 탐지 범위를 버릴까요?', ['저장하지 않은 내용이 사라집니다.'], '버리기')) return heads();
    take(want);
  };
  get('/custom.json').then(got => {
    customs = got.customs;
    if (dirty) return heads();
    let last = ''; try { last = localStorage.custom ?? ''; } catch { }
    take(last);
  }).catch(why => { take(''); tell(why.message, true); });
  paint();

  return {
    /** 분석에 넘길 설정. 화면에 그린 그대로다. 아무것도 정하지 않았으면 null. */
    value: () => draft.name || draft.ocr.length || draft.pixel.length || draft.object ? { ...draft, name: draft.name.trim() || '이름 없음' } : null,
    lock(on) { locked = on; stage.classList.toggle('locked', on); for (const p of parts) p.box.tabIndex = on ? -1 : 0; if (on) choose(null); },
  };
}
