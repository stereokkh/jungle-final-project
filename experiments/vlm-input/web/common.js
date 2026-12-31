// 화면마다 함께 쓰는 것. 방송 화면에서 읽은 글이 섞이므로 글은 모두 textContent로만 넣는다.

export function make(tag, kind, text, ...inside) {
  const one = document.createElement(tag);
  if (kind) one.className = kind;
  if (text != null) one.textContent = text;
  one.append(...inside.filter(x => x != null && x !== false));
  return one;
}
export function button(text, act, kind = '') {
  const one = make('button', kind, text);
  one.type = 'button';
  one.onclick = act;
  return one;
}
export const set = (one, text) => { if (one.textContent !== text) one.textContent = text; };
export const enc = encodeURIComponent;

const two = n => String(n).padStart(2, '0');
/** 00:15, 한 시간이 넘으면 1:00:15 */
export function clock(t) {
  const n = Math.max(0, Math.floor(t + 1e-6)), h = Math.floor(n / 3600);
  return `${h ? h + ':' : ''}${two(Math.floor(n / 60) % 60)}:${two(n % 60)}`;
}
/** 00:15.2 */
export function fine(t) {
  const n = Math.round(Math.max(0, t) * 10) / 10;
  return `${clock(n)}.${Math.round(n * 10) % 10}`;
}
export const range = (a, b) => `${clock(a)} ~ ${clock(b)}`;
export const fineRange = (a, b) => `${fine(a)} ~ ${fine(b)}`;

async function read(answer) {
  const got = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(Error(got.error ?? `서버가 답하지 못했습니다(${answer.status}).`), { status: answer.status });
  return got;
}
const lost = () => { throw Object.assign(Error('서버에 닿지 못했습니다. 서버가 켜져 있는지 확인해 주세요.'), { offline: true }); };
export const get = async path => read(await fetch(path).catch(lost));
export const post = async (path, body = '') => read(await fetch(path, { method: 'POST', body }).catch(lost));
export async function text(path) {
  const answer = await fetch(path).catch(lost);
  if (!answer.ok) throw Error('저장된 내용이 없습니다.');
  return answer.text();
}

/** 해설이 어떻게 됐는지 보여 주는 말과 색 */
export const PUT = { placed: ['삽입함', '#4fd08b'], late: ['늦어서 빠짐', '#ff5c5c'], long: ['자리보다 길어 빠짐', '#ff8a3d'], overlap: ['다른 해설과 겹쳐 빠짐', '#ff8a3d'], heard: ['소리로 알 수 있어 뺌', '#9aa1ab'], empty: ['해설할 내용 없음', '#9aa1ab'],
  failed: ['생성 실패', '#ff5c5c'], voiceless: ['음성 없음', '#ffd24d'] };
export const badge = (words, color) => { const one = make('span', 'badge tint', words); one.style.setProperty('--c', color); return one; };

let timer = 0;
export function toast(words, bad = false) {
  const one = document.getElementById('toast');
  one.textContent = words;
  one.className = bad ? 'on bad' : 'on';
  clearTimeout(timer);
  timer = setTimeout(() => { one.className = ''; }, bad ? 9000 : 5000);
}

/** 되돌릴 수 없는 일을 하기 전에 묻는다. */
export function ask(title, lines, yes) {
  return new Promise(done => {
    const box = make('dialog', 'ask'), head = make('h2', '', title);
    head.id = 'askTitle';
    box.setAttribute('aria-labelledby', 'askTitle');
    const no = button('취소', () => box.close('no'));
    box.append(head, ...lines.map(x => make('p', '', x)), make('div', 'line end', null, no, button(yes, () => box.close('yes'), 'danger')));
    box.onclose = () => { done(box.returnValue === 'yes'); box.remove(); };
    document.body.append(box);
    box.showModal();
    no.focus();
  });
}

// 파란색은 2초마다 뽑는 프레임에만 쓴다. 그래서 탐지 범위의 색에는 파란색이 없다.
export const BASE = '#4da3ff', OBJECT = '#b98cff', GONE = '#9aa1ab';
const COLORS = ['#ffd24d', '#ff8a3d', '#4fd08b', '#ff7ac6', '#c3e34f', '#ff5c5c', '#35d0c4', '#c79a6b'];
export const colorOf = (kind, i) => kind === 'object' ? OBJECT : COLORS[(i + (kind === 'ocr' ? 4 : 0)) % COLORS.length];
/** 결과를 만든 설정에서 이 이름의 칸이 쓰던 색. 분석을 시작할 때 화면에 보이던 색과 같다. */
export function areaColor(custom, kind, name) {
  const i = (custom?.[kind] ?? []).findIndex(x => x.name === name);
  return i < 0 ? GONE : colorOf(kind, i);
}
