// 메인: 나레이션 시작과 지금까지 한 테스트
import { ask, badge, button, clock, enc, get, GONE, make, post, set, toast } from '/web/common.js';

const STATES = { wait: '분석 대기 중', run: '분석 진행 중', finish: '결과 생성 중', done: '분석 완료', fail: '분석 실패' };
const day = t => new Date(t * 1000).toLocaleString('ko-KR', { month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit' });

export default function list(app) {
  const rows = new Map(), box = make('ul', 'tests'), note = make('p', 'muted', '목록을 불러오는 중입니다.'), count = make('span', 'muted');
  const start = button('나레이션 시작', () => { location.hash = 'capture'; }, 'main big');
  const upload = make('input'), bring = button('가져오기', () => upload.click(), 'big');
  upload.type = 'file'; upload.accept = '.zip,application/zip'; upload.hidden = true;
  upload.onchange = () => { const [file] = upload.files; upload.value = ''; if (file) take(file); };
  bring.title = '다른 사람이 내보낸 테스트 파일(.zip)을 목록에 넣습니다.';
  app.append(make('header', 'hero', null, make('div', '', null, make('h1', '', '해설 테스트'), make('p', 'muted', '화면을 공유해 해설을 만들고, 무엇을 보고 들어 만들었는지 돌아봅니다.')), make('div', 'line', null, bring, start, upload)),
    make('div', 'line heading', null, make('h2', '', '테스트한 영상'), count), note, box);
  let timer = 0, over = false;

  async function poll() {
    clearTimeout(timer);
    let next = 5000;
    try {
      const { tests } = await get('/tests.json');
      if (over) return;
      draw(tests);
      if (tests.some(t => ['wait', 'run', 'finish'].includes(t.state))) next = 1000;
    } catch (why) {
      if (over) return;
      note.hidden = false; note.className = 'bad'; set(note, why.message);
      next = 3000;
    }
    timer = setTimeout(poll, next);
  }

  function draw(tests) {
    note.hidden = tests.length > 0; note.className = 'muted';
    set(note, '아직 테스트한 영상이 없습니다. 나레이션 시작을 눌러 첫 테스트를 만들어 보세요.');
    set(count, tests.length ? `${tests.length}개` : '');
    const names = new Set(tests.map(t => t.name));
    for (const [name, one] of rows) if (!names.has(name)) { one.row.remove(); rows.delete(name); }
    tests.forEach((t, i) => {
      if (!rows.has(t.name)) rows.set(t.name, build(t));
      const one = rows.get(t.name);
      if (box.children[i] !== one.row) box.insertBefore(one.row, box.children[i] ?? null);
      fill(one, t);
    });
  }

  function build(t) {
    const one = { thumb: make('div', 'thumb'), length: make('span', 'length'), title: make('a', 'title', t.name), made: make('span', 'muted'),
      badge: make('span', 'badge'), step: make('span', 'step'), came: badge('가져옴', GONE), bar: make('progress'), error: make('p', 'bad') };
    one.bar.setAttribute('aria-label', `${t.name} 진행률`);
    one.thumb.append(one.length);
    one.drop = button('삭제', () => remove(t.name, one), 'quiet');
    one.drop.setAttribute('aria-label', `${t.name} 삭제`);
    one.send = button('내보내기', () => send(t.name), 'quiet');
    one.send.setAttribute('aria-label', `${t.name} 내보내기`);
    one.row = make('li', 'test', null, one.thumb, make('div', 'about', null, one.title, make('div', 'line', null, one.badge, one.came, one.step, one.made), one.bar, one.error), one.send, one.drop);
    // 줄 어디를 눌러도 열리되, 삭제 단추와 글을 끌어 고르는 것은 방해하지 않는다
    one.row.onclick = e => { if (one.open && !e.target.closest('button, a') && !getSelection().toString()) one.title.click(); };
    return one;
  }

  function fill(one, t) {
    const busy = ['wait', 'run', 'finish'].includes(t.state);
    one.open = t.open;
    one.row.className = `test ${t.state}${t.open ? ' open' : ''}`;
    if (t.open) one.title.href = `#t/${enc(t.name)}/frames`; else one.title.removeAttribute('href');
    if (t.thumb && !one.pictured) {
      one.pictured = true;
      const image = make('img');
      image.alt = ''; image.loading = 'lazy'; image.src = `/thumb?name=${enc(t.name)}`;
      image.onerror = () => { image.remove(); one.pictured = false; };
      one.thumb.prepend(image);
    }
    set(one.length, t.duration == null ? '--:--' : clock(t.duration));
    set(one.badge, STATES[t.state]); one.badge.className = `badge ${t.state}`;
    const left = t.left == null ? '' : ` · 약 ${t.left < 60 ? `${Math.max(1, t.left)}초` : `${Math.ceil(t.left / 60)}분`} 남음`;
    set(one.step, busy ? t.step + (t.part == null ? '' : ` ${Math.round(t.part * 100)}%`) + left + (t.seconds ? ` · ${clock(t.seconds)} 지남` : '') : '');
    one.step.hidden = !busy;
    set(one.made, t.made ? day(t.made) : '');
    one.bar.hidden = !busy || t.state === 'wait';
    if (t.part == null) one.bar.removeAttribute('value'); else one.bar.value = t.part;
    one.error.hidden = !t.error; set(one.error, t.error ? t.error + (t.open ? ' 끝나기 전까지의 결과는 볼 수 있습니다.' : '') : '');
    one.came.hidden = !t.got;
    one.send.disabled = !t.open; one.send.title = t.open ? '다른 컴퓨터에서 볼 수 있게 파일 하나로 저장합니다.' : busy ? '처리가 끝난 뒤에 내보낼 수 있습니다.' : '내보낼 결과가 없습니다.';
    one.drop.disabled = busy; one.drop.title = busy ? '처리가 끝난 뒤에 지울 수 있습니다.' : '';
  }

  function send(name) {
    const link = make('a');
    link.href = '/test/export?name=' + enc(name); link.download = name + '.zip';
    document.body.append(link); link.click(); link.remove();
    toast('파일로 묶어 내려받습니다. 녹화한 화면과 말소리, 채팅이 그대로 들어 있으니 보여 줘도 되는 사람에게만 보내세요.');
  }

  async function take(file) {
    bring.disabled = true; set(bring, '가져오는 중…');
    try {
      const { name } = await post('/test/import', file);
      toast(`‘${name}’을(를) 목록에 넣었습니다.`);
    } catch (why) { toast(why.message, true); }
    bring.disabled = false; set(bring, '가져오기');
    if (!over) poll();
  }

  async function remove(name, one) {
    if (!await ask('이 테스트를 삭제할까요?', [name, '원본 영상, 추출한 프레임, VLM 입력과 응답, 오디오·OCR 분석, 나레이션과 음성까지 모두 지웁니다. 되돌릴 수 없습니다.'], '삭제')) return;
    one.drop.disabled = true;
    try {
      await post('/test/delete?name=' + enc(name));
      toast(`‘${name}’을(를) 지웠습니다.`);
    } catch (why) { toast(why.message, true); }
    poll();
  }

  poll();
  return { close() { over = true; clearTimeout(timer); } };
}
