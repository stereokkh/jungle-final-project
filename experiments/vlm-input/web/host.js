// 진행자 등록. 사진 한 장과 이름을 받아 분석을 시작할 때 넘긴다. 사진은 이 탭의 메모리에만 있다
import { button, make, post, set } from '/web/common.js';

const SIDE = 768;  // 보내는 사진의 긴 변. 더 커도 알아보는 데 도움이 적고 요청만 커진다
let kept = { photos: [], name: '' };  // 새로고침하면 사라진다. 지금은 한 장만 쓰지만 여러 장으로 늘릴 수 있게 목록으로 둔다

/** 그림의 한 부분을 줄여 JPEG로 만든다. box는 그림을 1로 본 비율이다. */
async function shrink(from, w, h, [x0, y0, x1, y1] = [0, 0, 1, 1]) {
  const cw = (x1 - x0) * w, ch = (y1 - y0) * h, size = Math.min(1, SIDE / Math.max(cw, ch)), pad = make('canvas');
  pad.width = Math.max(1, Math.round(cw * size)); pad.height = Math.max(1, Math.round(ch * size));
  const pen = pad.getContext('2d'); pen.fillStyle = '#fff'; pen.fillRect(0, 0, pad.width, pad.height);  // 투명한 곳이 검게 바뀌지 않게 한다
  pen.drawImage(from, x0 * w, y0 * h, cw, ch, 0, 0, pad.width, pad.height);
  return new Promise((done, fail) => pad.toBlob(b => b ? done(b) : fail(Error('사진을 만들지 못했습니다.')), 'image/jpeg', .9));
}

/** 그림에서 진행자만 네모로 고르게 한다. whole이면 통째로 쓸 수도 있다. 고르지 않으면 null. */
function cut(from, w, h, whole) {
  return new Promise(done => {
    const still = make('canvas'), box = make('dialog', 'ask cut'), head = make('h2', '', '진행자만 네모로 고르기');
    still.width = w; still.height = h; still.getContext('2d').drawImage(from, 0, 0);
    head.id = 'cutTitle'; box.setAttribute('aria-labelledby', 'cutTitle');
    const mark = make('div', 'mark'), area = make('div', 'still', null, still, mark), use = button('이 부분 쓰기', () => box.close('yes'), 'main');
    let at = null; mark.hidden = true; use.disabled = true;
    const spot = e => { const r = area.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height].map(v => Math.min(1, Math.max(0, v))); };
    area.onpointerdown = e => {
      if (e.button) return;
      e.preventDefault(); area.setPointerCapture(e.pointerId);
      const [a, b] = spot(e);
      area.onpointermove = m => {
        const [c, d] = spot(m); at = [Math.min(a, c), Math.min(b, d), Math.max(a, c), Math.max(b, d)];
        Object.assign(mark.style, { left: `${at[0] * 100}%`, top: `${at[1] * 100}%`, width: `${(at[2] - at[0]) * 100}%`, height: `${(at[3] - at[1]) * 100}%` });
        mark.hidden = false; use.disabled = (at[2] - at[0]) * w < 24 || (at[3] - at[1]) * h < 24;
      };
      area.onpointerup = area.onpointercancel = () => { area.onpointermove = null; };
    };
    box.append(head, make('p', '', '얼굴이나 아바타가 꽉 차게 마우스로 끌어 주세요.'), area, make('div', 'line end', null, button('취소', () => box.close('no')), whole && button('전체 쓰기', () => box.close('whole')), use));
    box.onclose = () => { box.remove(); done(box.returnValue === 'whole' ? shrink(still, w, h) : box.returnValue === 'yes' && at ? shrink(still, w, h, at) : null); };
    document.body.append(box); box.showModal();
  });
}

/** panel: 오른쪽 칸, video: 분석할 화면, changed: 등록이 바뀌면 부른다, reveal: 이 탭을 앞에 보인다 */
export default function host(panel, video, changed, reveal) {
  let shown = '', busy = false;
  const photo = make('img', 'photo'), empty = make('div', 'photo none', '스크린샷을 Ctrl+V로 붙여넣거나 사진을 끌어다 놓으세요'), name = make('input'), file = make('input'), note = make('p', 'bad');
  Object.assign(name, { type: 'text', maxLength: 20, autocomplete: 'off', placeholder: '비우면 스트리머', value: kept.name });
  Object.assign(file, { type: 'file', accept: 'image/*', hidden: true }); photo.alt = '등록한 진행자 사진'; note.setAttribute('role', 'alert');
  const pick = button('사진 넣기', () => file.click()), crop = button('화면에서 잘라내기', () => take(() => cut(video, video.videoWidth, video.videoHeight))), drop = button('사진 지우기', () => { kept.photos = []; tell(''); draw(); }, 'quiet');
  const off = make('p', 'warn', 'LLM API를 사용해야 진행자를 알아봅니다. 분석 설정에서 켜 주세요.');
  const tell = words => { set(note, words); note.hidden = !words; };
  panel.append(make('section', 'host', null, make('h2', '', '진행자'),
    make('p', 'muted', '사진과 같은 사람이나 아바타가 나오면 해설에서 이름으로 부릅니다. 넣지 않아도 분석할 수 있습니다.'),
    photo, empty, make('div', 'line', null, pick, crop, drop, file), note, make('label', 'field', null, make('span', '', '이름'), name), off,
    make('p', 'muted', '방송에 나오는 모습 그대로 넣어 주세요. 사진은 해설을 요청할 때마다 구글(Gemini API)로 전송됩니다. 결과와 내보낸 파일에는 사진 없이 이름만 남습니다.')));

  /** 사진을 만드는 일 하나. 만드는 동안 다른 것을 누르지 못하게 한다. */
  async function take(work) {
    busy = true; tell(''); draw();
    try { const got = await work(); if (got) kept.photos = [got]; } catch (why) { tell(why.message); }
    busy = false; draw();
  }
  /** 파일, 붙여넣기, 끌어다 놓기로 들어온 사진. 스크린샷에는 다른 것도 찍혀 있어 진행자만 고르게 한다. */
  const open = one => take(async () => {
    const got = await createImageBitmap(one).catch(() => { throw Error('이 사진은 열 수 없습니다. JPG나 PNG로 넣어 주세요.'); });
    try { return await cut(got, got.width, got.height, true); } finally { got.close(); }
  });
  file.onchange = () => { const [one] = file.files; file.value = ''; if (one) open(one); };
  const free = () => !busy && !panel.disabled && !document.querySelector('dialog[open]');
  const image = data => [...data?.files ?? []].find(f => f.type.startsWith('image/'));
  /** 어느 탭을 보고 있어도 붙여넣을 수 있다. 글을 붙여넣는 것은 건드리지 않는다. */
  const paste = e => { const one = image(e.clipboardData); if (!one || !free()) return; e.preventDefault(); reveal(); open(one); };
  addEventListener('paste', paste);
  panel.ondragover = e => { if (![...e.dataTransfer.types].includes('Files')) return; e.preventDefault(); e.dataTransfer.dropEffect = free() ? 'copy' : 'none'; panel.classList.toggle('over', free()); };
  panel.ondragleave = e => { if (!panel.contains(e.relatedTarget)) panel.classList.remove('over'); };
  panel.ondrop = e => {
    e.preventDefault(); panel.classList.remove('over');  // 막지 않으면 브라우저가 이 화면 대신 사진을 연다
    if (!free()) return;
    const one = image(e.dataTransfer); if (one) open(one); else tell('사진 파일만 넣을 수 있습니다.');
  };
  name.oninput = () => { kept.name = name.value; changed(); };
  function draw() {
    const [one] = kept.photos;
    if (shown) URL.revokeObjectURL(shown);
    shown = one ? URL.createObjectURL(one) : '';
    if (one) photo.src = shown; else photo.removeAttribute('src');
    photo.hidden = !one; empty.hidden = !!one; drop.hidden = !one; set(pick, one ? '사진 바꾸기' : '사진 넣기');
    pick.disabled = drop.disabled = busy; crop.disabled = busy || !video.videoWidth; crop.title = video.videoWidth ? '' : '분석할 화면을 먼저 고르세요.';
    changed();
  }
  const ready = () => { crop.disabled = busy || !video.videoWidth; crop.title = video.videoWidth ? '' : '분석할 화면을 먼저 고르세요.'; };
  for (const act of ['loadedmetadata', 'emptied', 'resize']) video.addEventListener(act, ready);
  draw(); tell('');
  return {
    get on() { return kept.photos.length > 0; },
    get label() { return kept.photos.length ? kept.name.trim() || '스트리머' : ''; },
    api(on) { off.hidden = on; },
    /** 사진을 서버에 맡기고 분석 설정에 넣을 것을 준다. 등록하지 않았으면 null. */
    async give() { return kept.photos.length ? { ...await post('/host', kept.photos[0]), name: kept.name.trim() } : null; },
    close() { removeEventListener('paste', paste); if (shown) URL.revokeObjectURL(shown); },
  };
}
